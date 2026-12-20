from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase

from .models import Category, Product, Tag


class CatalogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.food = Category.objects.create(name="Food")
        cls.dog = Tag.objects.create(name="Dog")
        cls.product = Product.objects.create(
            name="Kibble", description="Chicken recipe", category=cls.food
        )

    def test_stale_save_cannot_restore_deleted_records_or_overwrite_audit_data(self):
        editor = get_user_model().objects.create_user(username="editor")
        empty_category = Category.objects.create(name="Toys")
        for record in (self.product, self.dog, empty_category):
            with self.subTest(model=type(record).__name__):
                stale = type(record).objects.get(pk=record.pk)
                record.delete(user=editor)
                stale.name = "Outdated edit"

                with self.assertRaisesMessage(ValidationError, "has been deleted"):
                    stale.save()

                stale.refresh_from_db()
                self.assertFalse(stale.is_active)
                self.assertEqual(stale.name, record.name)
                self.assertEqual(stale.updated_by, editor)
                self.assertEqual(stale.updated_at, record.updated_at)

    def test_product_can_have_no_tags(self):
        self.product.full_clean()
        self.assertFalse(self.product.tags.exists())

    def test_product_names_can_repeat(self):
        other = Product.objects.create(
            name=self.product.name,
            description="Beef recipe",
            category=self.food,
        )
        self.assertNotEqual(self.product.pk, other.pk)
        self.assertEqual(self.product.name, other.name)

    def test_required_fields(self):
        with self.assertRaises(ValidationError) as error:
            Product().full_clean()
        self.assertEqual(
            set(error.exception.message_dict), {"name", "description", "category"}
        )

    def test_only_active_category_and_tag_names_must_be_unique(self):
        for model in (Category, Tag):
            with self.subTest(model=model):
                original = model.objects.create(name="Travel")
                with self.assertRaises(IntegrityError), transaction.atomic():
                    model.objects.create(name="TRAVEL")
                original.delete()
                model.objects.create(name="travel")
                self.assertFalse(model.objects.get(pk=original.pk).is_active)

    def test_occupied_category_is_protected_until_last_active_product_is_deleted(self):
        with self.assertRaises(ProtectedError):
            self.food.delete()
        self.product.delete()
        self.food.delete()
        self.assertFalse(self.food.is_active)
        self.assertTrue(self.food.products.filter(pk=self.product.pk).exists())

    def test_bulk_category_deletion_is_all_or_nothing(self):
        Category.objects.create(name="Accessories")
        with self.assertRaises(ProtectedError):
            Category.objects.all().delete()
        self.assertEqual(Category.objects.active().count(), 2)

    def test_inactive_category_cannot_be_assigned_on_create_or_update(self):
        toys = Category.objects.create(name="Toys")
        toys.delete()
        with self.assertRaises(ValidationError):
            Product.objects.create(name="Ball", description="Rubber", category=toys)
        self.product.category = toys
        with self.assertRaises(ValidationError):
            self.product.save()

    def test_deleting_product_removes_only_its_links(self):
        other = self.food.products.create(name="Treats", description="Salmon")
        other.tags.add(self.dog)
        self.product.tags.add(self.dog, Tag.objects.create(name="Adult"))
        self.product.delete()
        self.assertFalse(self.product.tags.exists())
        self.assertEqual(list(self.dog.products.all()), [other])
        self.assertEqual(Tag.objects.active().count(), 2)
        self.assertEqual(list(Product.objects.active()), [other])

    def test_bulk_tag_deletion_removes_links_and_keeps_product_active(self):
        self.product.tags.add(self.dog, Tag.objects.create(name="Adult"))
        count, _ = Tag.objects.filter(products=self.product).delete()
        self.assertEqual(count, 2)
        self.assertEqual(Tag.objects.count(), 2)
        self.assertFalse(Tag.objects.active().exists())
        self.assertFalse(self.product.tags.exists())
        self.assertEqual(Product.objects.active().get(), self.product)

    def test_bulk_product_deletion_keeps_audit_data_and_is_idempotent(self):
        user = get_user_model().objects.create_user(username="editor")
        for record in (self.food, self.dog, self.product):
            self.assertTrue(record.is_active)
            self.assertIsNotNone(record.created_at)
            self.assertIsNotNone(record.updated_at)
        self.product.tags.add(self.dog)
        Product.objects.filter(tags=self.dog).delete(user=user)
        self.product.refresh_from_db()
        self.assertFalse(self.product.is_active)
        self.assertFalse(self.product.tags.exists())
        self.assertEqual(self.product.updated_by, user)
        self.assertGreater(self.product.updated_at, self.product.created_at)
        self.assertEqual(self.product.delete(), (0, {}))
        self.assertEqual(self.product.updated_by, user)

    def test_removing_user_preserves_catalog_records(self):
        user = get_user_model().objects.create_user(username="editor")
        tag = Tag.objects.create(name="Organic", created_by=user, updated_by=user)
        user.delete()
        tag.refresh_from_db()
        self.assertIsNone(tag.created_by)
        self.assertIsNone(tag.updated_by)
