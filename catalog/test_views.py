from django.test import TestCase
from django.urls import reverse

from .models import Category, Product, Tag


class ProductListTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.url = reverse("catalog:product_list")
        cls.food = Category.objects.create(name="Food")
        cls.kibble = cls.food.products.create(
            name="Kibble", description="Chicken recipe"
        )
        cls.kibble.tags.add(Tag.objects.create(name="Dog"))

    def test_public_landing_page(self):
        self.assertEqual(self.url, "/")
        response = self.client.get(self.url)
        self.assertTemplateUsed(response, "catalog/product_list.html")
        for text in (
            "Buddy's Pantry",
            "1 product",
            "Food",
            "Kibble",
            "Chicken recipe",
            "Dog",
        ):
            self.assertContains(response, text)

    def test_untagged_products_and_duplicate_names_have_stable_order(self):
        first = self.food.products.create(name="Biscuits", description="Oat")
        second = self.food.products.create(name="Biscuits", description="Beef")
        response = self.client.get(self.url)
        self.assertQuerySetEqual(
            response.context["products"], [first, second, self.kibble]
        )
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
        with self.assertNumQueries(4):
            self.client.get(self.url)
        other = Category.objects.create(name="Toys")
        other.products.create(name="Ball", description="Rubber").tags.add(
            Tag.objects.get()
        )
        with self.assertNumQueries(4):
            self.client.get(self.url)


class DescriptionSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.url = reverse("catalog:product_list")
        cls.food = Category.objects.create(name="Food")
        cls.kibble = cls.food.products.create(
            name="Kibble", description="Chicken dog food"
        )
        cls.food.products.create(name="Chicken bites", description="Turkey dog food")

    def test_partial_match_ignores_case_and_trims_spaces(self):
        with self.assertNumQueries(4):
            response = self.client.get(self.url, {"description": "  HIck  "})
        self.assertQuerySetEqual(response.context["products"], [self.kibble])
        self.assertContains(response, "1 product")
        self.assertContains(response, 'value="  HIck  "')
        self.assertContains(response, f'<a href="{self.url}">Clear</a>')

    def test_multiple_words_must_match_as_one_phrase(self):
        self.food.products.create(name="Mix", description="Chicken and dog biscuits")
        response = self.client.get(self.url, {"description": "chicken dog"})
        self.assertQuerySetEqual(response.context["products"], [self.kibble])

    def test_blank_search_shows_all_products(self):
        for term in ("", "   "):
            with self.subTest(term=term):
                response = self.client.get(self.url, {"description": term})
                self.assertContains(response, "2 products")

    def test_name_only_match_shows_search_empty_state(self):
        response = self.client.get(self.url, {"description": "Kibble"})
        self.assertContains(response, "No matching products")
        self.assertContains(response, "0 products")

    def test_sql_wildcards_are_literal(self):
        special = self.food.products.create(name="Sample", description="100% code_A")
        for term in ("%", "_"):
            with self.subTest(term=term):
                response = self.client.get(self.url, {"description": term})
                self.assertQuerySetEqual(response.context["products"], [special])

    def test_search_excludes_inactive_products_and_categories(self):
        self.kibble.delete()
        toys = Category.objects.create(name="Toys")
        toys.products.create(name="Toy", description="Chicken squeaker")
        Category.objects.filter(pk=toys.pk).update(is_active=False)
        response = self.client.get(self.url, {"description": "chicken"})
        self.assertQuerySetEqual(response.context["products"], [])


class ProductFilterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.url = reverse("catalog:product_list")
        cls.food = Category.objects.create(name="Food")
        treats = Category.objects.create(name="Treats")
        cls.dog = Tag.objects.create(name="Dog")
        cls.puppy = Tag.objects.create(name="Puppy")
        cls.tags = [cls.dog.pk, cls.puppy.pk]

        cls.meal = cls.food.products.create(name="Meal", description="Chicken")
        cls.meal.tags.add(cls.dog, cls.puppy, Tag.objects.create(name="Organic"))
        cls.snack = treats.products.create(name="Snack", description="Chicken")
        cls.snack.tags.add(cls.dog, cls.puppy)
        cls.kibble = cls.food.products.create(name="Kibble", description="Chicken")
        cls.kibble.tags.add(cls.dog)
        cls.pate = cls.food.products.create(name="Pâté", description="Salmon")
        cls.pate.tags.add(cls.dog, cls.puppy)

    def test_category_alone(self):
        response = self.client.get(self.url, {"category": self.food.pk})
        self.assertQuerySetEqual(
            response.context["products"], [self.kibble, self.meal, self.pate]
        )

    def test_single_tag(self):
        response = self.client.get(self.url, {"tags": self.puppy.pk})
        self.assertQuerySetEqual(
            response.context["products"], [self.meal, self.pate, self.snack]
        )

    def test_all_tags_required_and_repeated_ids_count_once(self):
        response = self.client.get(self.url, {"tags": self.tags + [self.dog.pk]})
        self.assertQuerySetEqual(
            response.context["products"], [self.meal, self.pate, self.snack]
        )
        self.assertContains(response, "<li>Organic</li>")

    def test_combined_filters_and_selected_values(self):
        params = {"description": "chick", "category": self.food.pk, "tags": self.tags}
        with self.assertNumQueries(6):
            response = self.client.get(self.url, params)
        self.assertQuerySetEqual(response.context["products"], [self.meal])
        self.assertContains(
            response, f'<option value="{self.food.pk}" selected>Food</option>'
        )
        self.assertContains(response, " checked", count=2)
        self.assertContains(response, 'value="chick"')
        other = self.food.products.create(name="Mix", description="Chicken")
        other.tags.add(self.dog, self.puppy)
        with self.assertNumQueries(6):
            response = self.client.get(self.url, params)
        self.assertQuerySetEqual(response.context["products"], [self.meal, other])

    def test_choices_include_unused_active_records_and_exclude_deleted_records(self):
        Category.objects.create(name="Accessories")
        Tag.objects.create(name="Outdoor")
        Category.objects.create(name="Old category").delete()
        Tag.objects.create(name="Old tag").delete()
        response = self.client.get(
            self.url, {"category": self.food.pk, "tags": self.tags}
        )
        self.assertContains(response, "Accessories")
        self.assertContains(response, "Outdoor")
        self.assertNotContains(response, "Old category")
        self.assertNotContains(response, "Old tag")

    def test_unused_choice_returns_no_matches(self):
        unused = Tag.objects.create(name="Outdoor")
        response = self.client.get(self.url, {"tags": unused.pk})
        self.assertContains(response, "No matching products")
        self.assertFalse(response.context["form"].errors)

    def test_invalid_or_deleted_choices_return_errors_and_no_products(self):
        category = Category.objects.create(name="Retired")
        category.delete()
        self.puppy.delete()
        for field, value in (
            ("category", "abc"),
            ("category", category.pk),
            ("category", 99999),
            ("tags", [self.dog.pk, "invalid"]),
            ("tags", self.tags),
            ("tags", [99999]),
        ):
            with self.subTest(field=field, value=value):
                response = self.client.get(self.url, {field: value})
                self.assertIn(field, response.context["form"].errors)
                self.assertContains(response, "Choose ")
                self.assertQuerySetEqual(response.context["products"], [])
