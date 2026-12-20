from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import ProtectedError
from django.db.models.functions import Lower
from django.utils import timezone


class CatalogQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)

    def delete(self, *, user=None):
        if self.query.is_sliced or self._fields is not None:
            raise TypeError("Delete requires an unsliced queryset of model instances.")

        with transaction.atomic(using=self.db):
            # Removing tag links can change which rows match the original query.
            ids = list(self.active().values_list("pk", flat=True).distinct())
            if not ids:
                return 0, {}
            self.model.prepare_deletion(ids, using=self.db)
            count = (
                self.model.objects.using(self.db)
                .filter(pk__in=ids)
                .update(is_active=False, updated_at=timezone.now(), updated_by=user)
            )
        self._result_cache = None
        return count, {self.model._meta.label: count}

    delete.alters_data = True
    delete.queryset_only = True


class BaseModel(models.Model):
    is_active = models.BooleanField(default=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        editable=False,
        related_name="+",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        editable=False,
        related_name="+",
    )

    objects = CatalogQuerySet.as_manager()

    class Meta:
        abstract = True
        ordering = ["name", "pk"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if self.pk is None or not self.is_active:
            return super().save(*args, **kwargs)

        using = kwargs.get("using") or self._state.db or "default"
        with transaction.atomic(using=using):
            # A copy loaded before deletion still carries is_active=True.
            records = type(self).objects.using(using)
            if records.filter(pk=self.pk, is_active=False).exists():
                raise ValidationError(
                    "This record has been deleted and cannot be updated."
                )
            super().save(*args, **kwargs)

    @staticmethod
    def prepare_deletion(ids, *, using):
        """Validate or clean up relationships before soft deletion."""
        raise NotImplementedError("Subclasses must implement prepare_deletion().")

    def delete(self, using=None, keep_parents=False, *, user=None):
        if self.pk is None:
            raise ValueError("Cannot delete an unsaved record.")
        records = type(self).objects.using(using or self._state.db).filter(pk=self.pk)
        result = records.delete(user=user)
        self.refresh_from_db(using=records.db)
        return result

    delete.alters_data = True


class Category(BaseModel):
    name = models.CharField(max_length=100)

    class Meta(BaseModel.Meta):
        verbose_name_plural = "categories"
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                condition=models.Q(is_active=True),
                name="unique_active_category_name_ci",
            )
        ]

    @staticmethod
    def prepare_deletion(ids, *, using):
        products = Product.objects.using(using).active().filter(category_id__in=ids)
        if products:
            raise ProtectedError("Reassign or delete active products first.", products)


class Tag(BaseModel):
    name = models.CharField(max_length=50)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                condition=models.Q(is_active=True),
                name="unique_active_tag_name_ci",
            )
        ]

    @staticmethod
    def prepare_deletion(ids, *, using):
        Product.tags.through.objects.using(using).filter(tag_id__in=ids).delete()


class ProductQuerySet(CatalogQuerySet):
    def search(self, term):
        return self.filter(description__icontains=term)

    def filter_by_category(self, category):
        return self.filter(category=category)

    def filter_by_tags(self, tags):
        tag_ids = {tag.pk for tag in tags}
        if not tag_ids:
            return self
        # Count only selected tags so additional tags never disqualify a product.
        return (
            self.filter(tags__in=tag_ids)
            .alias(matched_tags=models.Count("tags", distinct=True))
            .filter(matched_tags=len(tag_ids))
            .order_by(*self.model._meta.ordering)  # Grouping drops default ordering.
        )


class Product(BaseModel):
    objects = ProductQuerySet.as_manager()

    name = models.CharField(max_length=200)
    description = models.TextField()
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
        limit_choices_to={"is_active": True},
    )
    tags = models.ManyToManyField(
        Tag,
        related_name="products",
        blank=True,
        limit_choices_to={"is_active": True},
    )

    def save(self, *args, **kwargs):
        using = kwargs.get("using") or self._state.db or "default"
        with transaction.atomic(using=using):
            if (
                self.is_active
                and not Category.objects.using(using)
                .active()
                .filter(pk=self.category_id)
                .exists()
            ):
                raise ValidationError({"category": "Select an active category."})
            super().save(*args, **kwargs)

    @staticmethod
    def prepare_deletion(ids, *, using):
        Product.tags.through.objects.using(using).filter(product_id__in=ids).delete()
