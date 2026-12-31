from django.contrib import admin

from .models import Destination, DocumentTemplate, Programme, Scholarship, SiteConfig


@admin.register(SiteConfig)
class SiteConfigAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not SiteConfig.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DocumentTemplate)
class DocumentTemplateAdmin(admin.ModelAdmin):
    list_display = ["name", "level", "country", "position"]
    list_editable = ["position"]


class SharedOnly(admin.ModelAdmin):
    """The admin manages the shared catalogue; students' own rows stay private."""

    def get_queryset(self, request):
        return super().get_queryset(request).filter(owner__isnull=True)

    def get_exclude(self, request, obj=None):
        return ["owner"]


@admin.register(Programme)
class ProgrammeAdmin(SharedOnly):
    list_display = ["name", "university", "country", "level", "deadline", "page_state"]
    list_filter = ["country", "level", "page_state"]
    search_fields = ["name", "university", "field"]


@admin.register(Scholarship)
class ScholarshipAdmin(SharedOnly):
    list_display = ["name", "provider", "country", "deadline", "round_closed", "checked_on", "page_state"]
    list_filter = ["country"]
    search_fields = ["name", "provider"]


@admin.register(Destination)
class DestinationAdmin(admin.ModelAdmin):
    list_display = ["country", "visa_name", "checked_on", "published"]
    list_filter = ["published"]
    prepopulated_fields = {"slug": ["country"]}
