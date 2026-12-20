from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Category, Product, Tag


class AdminSmokeTests(TestCase):
    def test_admin_login_page_loads(self):
        response = self.client.get(reverse("admin:login"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "admin/login.html")


class CatalogAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.editor = get_user_model().objects.create_superuser(username="editor")
        cls.food = Category.objects.create(name="Food")
        cls.dog = Tag.objects.create(name="Dog")
        cls.product = Product.objects.create(
            name="Kibble", category=cls.food, description="Chicken recipe"
        )
        cls.product.tags.add(cls.dog)

    def setUp(self):
        self.client.force_login(self.editor)

    def test_submitting_an_open_form_after_deletion_does_not_restore_record(self):
        url = reverse("admin:catalog_tag_change", args=[self.dog.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.dog.delete(user=self.editor)

        response = self.client.post(url, {"name": "Outdated edit"}, follow=True)

        self.assertContains(response, "doesn’t exist")
        self.dog.refresh_from_db()
        self.assertFalse(self.dog.is_active)
        self.assertEqual(self.dog.name, "Dog")

    def test_create_and_edit_record_different_users(self):
        response = self.client.post(reverse("admin:catalog_tag_add"), {"name": "Cat"})
        self.assertEqual(response.status_code, 302)
        tag = Tag.objects.get(name="Cat")
        self.assertEqual(tag.created_by, self.editor)
        self.assertEqual(tag.updated_by, self.editor)

        other = get_user_model().objects.create_superuser(username="other")
        self.client.force_login(other)
        url = reverse("admin:catalog_tag_change", args=[tag.pk])
        self.client.post(url, {"name": "Kitten"})
        tag.refresh_from_db()
        self.assertEqual(tag.name, "Kitten")
        self.assertEqual(tag.created_by, self.editor)
        self.assertEqual(tag.updated_by, other)

    def test_duplicate_names_are_form_errors_and_deleted_names_can_be_reused(self):
        for model, record in (("category", self.food), ("tag", self.dog)):
            with self.subTest(model=model):
                url = reverse(f"admin:catalog_{model}_add")
                response = self.client.post(url, {"name": record.name.upper()})
                self.assertContains(response, "already exists")
        self.dog.delete()
        response = self.client.post(reverse("admin:catalog_tag_add"), {"name": "DOG"})
        self.assertEqual(response.status_code, 302)

    def test_single_delete_requires_confirmation_and_hides_product(self):
        url = reverse("admin:catalog_product_delete", args=[self.product.pk])
        self.assertContains(self.client.get(url), "Kibble")
        self.assertTrue(Product.objects.active().exists())
        self.assertEqual(self.client.post(url, {"post": "yes"}).status_code, 302)
        self.product.refresh_from_db()
        self.assertFalse(self.product.is_active)
        self.assertEqual(self.product.updated_by, self.editor)
        self.assertFalse(self.product.tags.exists())
        listing = self.client.get(reverse("admin:catalog_product_changelist"))
        self.assertEqual(listing.context["cl"].result_count, 0)
        edit = reverse("admin:catalog_product_change", args=[self.product.pk])
        self.assertEqual(self.client.get(edit).status_code, 302)

    def test_category_delete_checks_only_active_products(self):
        url = reverse("admin:catalog_category_delete", args=[self.food.pk])
        blocked = self.client.post(url, {"post": "yes"})
        self.assertContains(blocked, "Kibble")
        self.assertTrue(Category.objects.active().exists())
        self.product.delete()
        self.assertEqual(self.client.post(url, {"post": "yes"}).status_code, 302)
        self.food.refresh_from_db()
        self.assertFalse(self.food.is_active)

    def test_mixed_category_selection_is_protected(self):
        toys = Category.objects.create(name="Toys")
        data = {
            "action": "delete_selected",
            "_selected_action": [self.food.pk, toys.pk],
            "post": "yes",
        }
        response = self.client.post(reverse("admin:catalog_category_changelist"), data)
        self.assertContains(response, "Kibble")
        self.assertEqual(Category.objects.active().count(), 2)

    def test_bulk_delete_preserves_tags_and_attributes_deletion(self):
        second = Tag.objects.create(name="Adult")
        url = reverse("admin:catalog_tag_changelist")
        data = {
            "action": "delete_selected",
            "_selected_action": [self.dog.pk, second.pk],
        }
        self.assertContains(self.client.post(url, data), "Adult")
        self.assertEqual(Tag.objects.active().count(), 2)
        response = self.client.post(url, {**data, "post": "yes"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            Tag.objects.filter(is_active=False, updated_by=self.editor).count(), 2
        )
        self.assertFalse(self.product.tags.exists())

    def test_product_form_excludes_deleted_choices_and_rejects_invalid_ids(self):
        old = Category.objects.create(name="Retired category")
        old.delete()
        self.dog.delete()
        url = reverse("admin:catalog_product_add")
        page = self.client.get(url)
        self.assertNotContains(page, "Retired category")
        self.assertNotContains(page, ">Dog<")
        response = self.client.post(
            url,
            {
                "name": "Treats",
                "description": "Beef",
                "category": old.pk,
                "tags": [self.dog.pk],
            },
        )
        self.assertEqual(
            set(response.context["adminform"].form.errors), {"category", "tags"}
        )


class SampleCatalogTests(TestCase):
    fixtures = ["pet_store.json"]

    def test_sample_data_loads_without_users(self):
        self.assertFalse(get_user_model().objects.exists())
        self.assertGreaterEqual(Category.objects.active().count(), 5)
        self.assertGreaterEqual(Tag.objects.active().count(), 10)
        products = Product.objects.active().filter(category__is_active=True)
        self.assertGreaterEqual(products.count(), 20)
        self.assertTrue(
            products.filter(
                category__name="Food", tags__name="Dog", description__icontains="chick"
            ).exists()
        )
