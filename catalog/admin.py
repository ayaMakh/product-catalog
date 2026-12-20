from django import forms
from django.contrib import admin
from django.db.models import Value
from django.db.models.functions import Lower

from .models import Category, Product, Tag


class CatalogAdmin(admin.ModelAdmin):
    list_display = ("name", "updated_at", "updated_by")
    list_select_related = ("updated_by",)
    search_fields = ("name",)
    readonly_fields = ("created_at", "created_by", "updated_at", "updated_by")

    def get_queryset(self, request):
        return super().get_queryset(request).active()

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)

    def delete_model(self, request, obj):
        obj.delete(user=request.user)

    def delete_queryset(self, request, queryset):
        queryset.delete(user=request.user)

    def get_deleted_objects(self, objs, request):
        # The default preview follows physical cascades, including inactive rows.
        labels = [str(obj) for obj in objs]
        return labels, {self.opts.verbose_name_plural: len(labels)}, set(), []


class UniqueNameForm(forms.ModelForm):
    def clean_name(self):
        # Django skips the conditional constraint when is_active isn't on the form.
        name = self.cleaned_data["name"]
        model = type(self.instance)
        others = model.objects.active().exclude(pk=self.instance.pk)
        if (
            others.alias(lower_name=Lower("name"))
            .filter(lower_name=Lower(Value(name)))
            .exists()
        ):
            raise forms.ValidationError(
                f"A {model._meta.verbose_name} with this name already exists."
            )
        return name


@admin.register(Category)
class CategoryAdmin(CatalogAdmin):
    form = UniqueNameForm

    def get_deleted_objects(self, objs, request):
        labels, counts, perms, _ = super().get_deleted_objects(objs, request)
        products = Product.objects.active().filter(category__in=objs)
        return labels, counts, perms, [str(product) for product in products]


@admin.register(Tag)
class TagAdmin(CatalogAdmin):
    form = UniqueNameForm


@admin.register(Product)
class ProductAdmin(CatalogAdmin):
    list_display = ("name", "category", "updated_at", "updated_by")
    list_select_related = ("category", "updated_by")
    list_filter = (
        ("category", admin.RelatedOnlyFieldListFilter),
        ("tags", admin.RelatedOnlyFieldListFilter),
    )
    search_fields = ("name", "description")
    filter_horizontal = ("tags",)
