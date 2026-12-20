from django.db.models import Prefetch
from django.views.generic import ListView

from .forms import ProductFilterForm
from .models import Product, Tag


class ProductListView(ListView):
    model = Product
    context_object_name = "products"

    def get_queryset(self):
        self.form = ProductFilterForm(self.request.GET)
        products = Product.objects.active().filter(category__is_active=True)
        if not self.form.is_valid():
            return products.none()

        description = self.form.cleaned_data["description"]
        if description:
            products = products.search(description)

        category = self.form.cleaned_data["category"]
        if category:
            products = products.filter_by_category(category)

        tags = self.form.cleaned_data["tags"]
        if tags:
            products = products.filter_by_tags(tags)

        return (
            products
            .select_related("category")
            .prefetch_related(
                Prefetch("tags", queryset=Tag.objects.active(), to_attr="active_tags")
            )
        )

    def get_context_data(self, **kwargs):
        return super().get_context_data(form=self.form, **kwargs)
