from django.test import TestCase
from django.urls import reverse

from .models import Category, Product, Tag


class ProductListTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.url = reverse("catalog:product_list")
        cls.food = Category.objects.create(name="Food")
        cls.kibble = cls.food.products.create(name="Kibble", description="Chicken recipe")
        cls.kibble.tags.add(Tag.objects.create(name="Dog"))

    def test_public_landing_page(self):
        self.assertEqual(self.url, "/")
        response = self.client.get(self.url)
        self.assertTemplateUsed(response, "catalog/product_list.html")
        for text in ("Buddy's Pantry", "1 product", "Food", "Kibble", "Chicken recipe", "Dog"):
            self.assertContains(response, text)

    def test_untagged_products_and_duplicate_names_have_stable_order(self):
        first = self.food.products.create(name="Biscuits", description="Oat")
        second = self.food.products.create(name="Biscuits", description="Beef")
        response = self.client.get(self.url)
        self.assertQuerySetEqual(response.context["products"], [first, second, self.kibble])
        self.assertContains(response, "Biscuits", count=2)
        self.assertContains(response, "3 products")

    def test_inactive_category_hides_only_its_products_even_if_save_was_bypassed(self):
        toys = Category.objects.create(name="Toys")
        ball = toys.products.create(name="Ball", description="Rubber")
        Category.objects.filter(pk=self.food.pk).update(is_active=False)
        response = self.client.get(self.url)
        self.assertQuerySetEqual(response.context["products"], [ball])
        self.assertNotContains(response, "Kibble")

    def test_empty_catalog_message(self):
        self.kibble.delete()
        response = self.client.get(self.url)
        self.assertContains(response, "No products are available right now.")

    def test_deleted_product_in_active_category_is_hidden(self):
        self.kibble.delete()
        response = self.client.get(self.url)
        self.assertNotContains(response, "Kibble")
        self.assertContains(response, "0 products")

    def test_inactive_tag_is_hidden_even_if_still_linked(self):
        Tag.objects.update(is_active=False)
        response = self.client.get(self.url)
        self.assertNotContains(response, "Dog")
        self.assertContains(response, "Kibble")

    def test_description_is_escaped(self):
        self.food.products.create(name="Sample", description="<b>Fresh</b>")
        self.assertContains(self.client.get(self.url), "&lt;b&gt;Fresh&lt;/b&gt;")

    def test_post_is_not_allowed(self):
        self.assertEqual(self.client.post(self.url).status_code, 405)

    def test_query_count_does_not_grow_with_products(self):
        with self.assertNumQueries(2):
            self.client.get(self.url)
        other = Category.objects.create(name="Toys")
        other.products.create(name="Ball", description="Rubber").tags.add(Tag.objects.get())
        with self.assertNumQueries(2):
            self.client.get(self.url)
