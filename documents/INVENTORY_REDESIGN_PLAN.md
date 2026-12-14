# Inventory Redesign Plan

## Current State Analysis

### Ingredient Library (`/library`)
- **Purpose**: Master catalog of all available ingredients from suppliers
- **Visual Design**: Modern, clean with:
  - Category cards with colored icons (amber for fermentables, green for hops, purple for yeasts)
  - Tabbed interface for each ingredient type
  - "Recently Added" sections showing latest catalog entries
  - Hover effects and smooth transitions
  - Search and filter capabilities

### Inventory (`/inventory`)
- **Purpose**: Track physical stock of ingredients owned
- **Current Design**: Utilitarian with:
  - Basic stat cards showing counts and total amounts
  - Low stock warnings
  - Quick action buttons for adding items
  - Missing visual polish and consistency

## Problem Statement

The Inventory and Library pages serve related but distinct purposes:
- **Library** = "What ingredients exist and their specifications"
- **Inventory** = "What Library ingredients I physically have in stock"

However, they currently:
1. Look completely different (inconsistent UX)
2. Don't show the relationship between them
3. Lack visual hierarchy and polish in Inventory

## Proposed Solution

### Design Alignment
Redesign Inventory to match Library's visual style while maintaining its unique purpose:

#### 1. **Visual Consistency**
- Use the same card design with colored icon backgrounds
- Implement tabbed interface like Library
- Match color scheme and typography
- Add hover effects and transitions

#### 2. **Enhanced Information Architecture**
```
Inventory Overview (Tab)
├── Stats Cards (like Library but with stock quantities)
│   ├── Fermentables: X items (Y kg total) [Low Stock: Z]
│   ├── Hops: X items (Y g total) [Low Stock: Z]
│   ├── Yeasts: X items (Y units) [Low Stock: Z]
│   └── Misc: X items (Y g total) [Low Stock: Z]
├── Recently Added to Inventory (last 5-10 items)
└── Low Stock Alerts (if any)

Fermentables Tab
├── Filter/Search bar
├── Quick Add from Library button
├── List of inventory items showing:
│   ├── Name (linked to Library entry)
│   ├── Current stock amount
│   ├── Purchase date / Expiry date
│   ├── Location (where stored)
│   └── Actions (Update qty, Remove, View in Library)
└── Empty state: "Add items from Library to inventory"

[Similar for Hops, Yeasts, Misc tabs]
```

#### 3. **Library Integration**
- Each inventory item clearly shows it's linked to a Library entry
- "Add from Library" button opens modal to select Library items
- Quick view of Library specifications from inventory
- Ability to convert Library item → Inventory item with quantity

#### 4. **Stock Management Features**
- Color-coded stock levels (green=good, yellow=low, red=critical)
- Quick adjust quantity buttons (+/-) 
- Batch operations (update multiple items)
- Purchase history and cost tracking
- Location/storage information

### Layout Comparison

#### Library Overview Card:
```
┌─────────────────────────────┐
│ Malts & Grains              │
│ ┌───┐                       │
│ │ 🌾│  42                    │
│ └───┘                       │
└─────────────────────────────┘
```

#### Inventory Card (Proposed):
```
┌─────────────────────────────┐
│ Malts & Grains              │
│ ┌───┐                       │
│ │ 🌾│  15  ⚠️ 3 low         │
│ └───┘  23.5 kg total        │
└─────────────────────────────┘
```

### Component Reuse Strategy

1. **Shared Components**:
   - Card layout structure
   - Icon backgrounds with colors
   - Tab navigation
   - Search/filter bars
   - Empty states

2. **Inventory-Specific**:
   - Stock level indicators
   - Quantity adjustment controls
   - Low stock badges
   - Purchase/expiry date fields

3. **Library-Specific**:
   - Supplier information
   - Technical specifications
   - BeerXML import

## Implementation Steps

### Phase 1: Visual Alignment (1-2 hours)
1. Update Inventory overview page:
   - Replace basic stats with styled cards matching Library
   - Add tab navigation structure
   - Implement color-coded icons
   - Add "Recently Added to Inventory" section

### Phase 2: Enhanced Inventory List (2-3 hours)
2. Create individual inventory tabs (Fermentables, Hops, etc.):
   - Table/card hybrid view like Library
   - Show stock quantities prominently
   - Add stock level indicators
   - Link to Library entries

### Phase 3: Library Integration (2-3 hours)
3. Connect Inventory to Library:
   - "Add from Library" modal/page
   - Show Library details in inventory view
   - Quick conversion flow: Library → Inventory
   - Breadcrumb navigation between pages

### Phase 4: Stock Management (2-3 hours)
4. Enhanced stock features:
   - Quick adjust quantity buttons
   - Purchase/expiry date tracking
   - Storage location fields
   - Cost tracking per item

## Data Model Considerations

Current architecture already supports this:
```python
# Library Models (master catalog)
LibraryFermentable
LibraryHop
LibraryYeast
LibraryMisc

# Inventory Models (stock tracking)
InventoryFermentable (has library_fermentable_id FK)
InventoryHop (has library_hop_id FK)
InventoryYeast (has library_yeast_id FK)
InventoryMisc (has library_misc_id FK)
```

Each inventory item should:
- Reference its Library entry (already exists)
- Store quantity, purchase date, location, cost
- Track stock level status

## Success Metrics

1. **Visual Consistency**: Inventory looks like it's part of the same app as Library
2. **User Flow**: Users can easily:
   - See what they have in stock
   - Add library items to inventory
   - Update quantities
   - Find low stock items
3. **Performance**: Page loads in <2s, smooth transitions
4. **Mobile Responsive**: Works well on tablet/phone

## Next Steps

1. Review and approve design direction
2. Start with Phase 1 (visual alignment)
3. Iterate based on user feedback
4. Add advanced features in later phases

## Notes

- Keep the low stock warning system (it's useful)
- Consider adding barcode scanning for mobile
- Future: Integration with purchase orders
- Future: Auto-deduct from inventory when brewing recipes
