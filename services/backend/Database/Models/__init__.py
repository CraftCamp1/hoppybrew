# services/backend/Database/Models/__init__.py

from .recipes import Recipes
from .batches import Batches
from .batch_logs import BatchLogs
from .batch_workflow_history import BatchWorkflowHistory
from .style_guidelines import StyleGuidelines, StyleGuidelineSource
from .styles import Styles
from .beer_styles import BeerStyle, StyleCategory
from .questions import Questions
from .choices import Choices
from .Ingredients.Fermentables.grain import RecipeGrain, InventoryGrain
from .Ingredients.Fermentables.adjunct import RecipeAdjunct, InventoryAdjunct
from .Ingredients.Fermentables.dry_extract import (
    RecipeDryExtract,
    InventoryDryExtract,
)
from .Ingredients.Fermentables.liquid_extract import (
    RecipeLiquidExtract,
    InventoryLiquidExtract,
)
from .Ingredients.Fermentables.other import RecipeOther, InventoryOther
from .Ingredients.Fermentables.sugar import RecipeSugar, InventorySugar
from .Profiles.equipment_profiles import EquipmentProfiles
from .Profiles.mash_profiles import MashProfiles, MashStep
from .Profiles.water_profiles import WaterProfiles
from .Profiles.fermentation_profiles import FermentationProfiles, FermentationSteps
from .Ingredients.fermentables import RecipeFermentable, InventoryFermentable
from .Ingredients.hops import RecipeHop, InventoryHop
from .Ingredients.miscs import RecipeMisc, InventoryMisc
from .Ingredients.yeasts import RecipeYeast, InventoryYeast
from .Ingredients.ingredient_substitutes import (
    IngredientSubstituteGroup,
    IngredientSubstituteEntry,
)
from .Ingredients.ingredient_library import (
    Supplier,
    PriceHistory,
    LibraryFermentable,
    LibraryHop,
    LibraryYeast,
    LibraryMisc,
)
from .Suppliers import (
    ScrapingSupplier,
    ScraperConfiguration,
    SupplierProduct,
    SupplierProductTag,
    ScraperLog,
)
from .yeast_management import YeastStrain, YeastHarvest
from .references import References
from .devices import Device
from .device_assignments import DeviceAssignment
from .fermentation_readings import FermentationReadings
from .batch_annotations import BatchAnnotation
from .batch_steps import BatchStep
from .tastings import Tasting, TastingPhoto
from .batch_kegs import BatchKeg
from .recipe_versions import RecipeVersion
from .recipe_attachments import RecipeAttachment
from .order_attachments import OrderAttachment
from .batch_tasks import BatchTask
from .beer_style_refresh_run import BeerStyleRefreshRun
from .app_settings import AppSettings
from .batch_schedule import BatchSchedule
from .batch_ingredients import BatchIngredient, InventoryTransaction
from .users import Users
from .notifications import NotificationSettings, NotificationLog
from .ai_chat import AIChat, AIMessage, AIPhotoConsent, AIProposal, AISettings, AIUsage
from .video_library import (
    VideoLibraryConfig,
    VideoChannel,
    VideoPlaylist,
    Video,
    VideoPlaylistItem,
    VideoUserState,
)
from .stock_ledger import (
    StockItem,
    StockTransaction,
    WantedItem,
    CostAnalysisSummary,
)

__all__ = [
    "Recipes",
    "Batches",
    "BatchLogs",
    "BatchWorkflowHistory",
    "StyleGuidelines",
    "StyleGuidelineSource",
    "Styles",
    "BeerStyle",
    "StyleCategory",
    "Questions",
    "Choices",
    "RecipeGrain",
    "InventoryGrain",
    "RecipeAdjunct",
    "InventoryAdjunct",
    "RecipeDryExtract",
    "InventoryDryExtract",
    "RecipeLiquidExtract",
    "InventoryLiquidExtract",
    "RecipeOther",
    "InventoryOther",
    "RecipeSugar",
    "InventorySugar",
    "EquipmentProfiles",
    "MashProfiles",
    "MashStep",
    "WaterProfiles",
    "FermentationProfiles",
    "FermentationSteps",
    "RecipeFermentable",
    "InventoryFermentable",
    "RecipeHop",
    "InventoryHop",
    "RecipeMisc",
    "InventoryMisc",
    "RecipeYeast",
    "InventoryYeast",
    # Ingredient Library (Master Catalog)
    "Supplier",
    "PriceHistory",
    "LibraryFermentable",
    "LibraryHop",
    "LibraryYeast",
    "LibraryMisc",
    # Yeast Management
    "YeastStrain",
    "YeastHarvest",
    # Supplier Management & Web Scraping
    "ScrapingSupplier",
    "ScraperConfiguration",
    "SupplierProduct",
    "SupplierProductTag",
    "ScraperLog",
    "References",
    "Device",
    "DeviceAssignment",
    "FermentationReadings",
    "BatchAnnotation",
    "BatchStep",
    "Tasting",
    "TastingPhoto",
    "BatchKeg",
    "RecipeVersion",
    "RecipeAttachment",
    "OrderAttachment",
    "BatchTask",
    "BeerStyleRefreshRun",
    "AppSettings",
    "IngredientSubstituteGroup",
    "IngredientSubstituteEntry",
    "BatchSchedule",
    "BatchIngredient",
    "InventoryTransaction",
    "Users",
    "NotificationSettings",
    "NotificationLog",
    # Video library (#560)
    "VideoLibraryConfig",
    "VideoChannel",
    "VideoPlaylist",
    "Video",
    "VideoPlaylistItem",
    "VideoUserState",
    # AI chat
    "AISettings",
    "AIChat",
    "AIMessage",
    "AIProposal",
    "AIUsage",
    "AIPhotoConsent",
    # Inventory Ledger (Transaction-based inventory)
    "StockItem",
    "StockTransaction",
    "WantedItem",
    "CostAnalysisSummary",
]
