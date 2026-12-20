from django.db.models import Prefetch
from django.views.generic import ListView

from .models import Product, Tag


class ProductListView(ListView):
    model = Product
    context_object_name = "products"

    def get_queryset(self):
        return (
            Product.objects.active()
            .filter(category__is_active=True)
            .select_related("category")
            .prefetch_related(
                Prefetch("tags", queryset=Tag.objects.active(), to_attr="active_tags")
            )
        )
