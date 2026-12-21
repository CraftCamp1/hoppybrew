# Batch Workflow System - HoppyBrew

This document describes the comprehensive batch workflow system inspired by Brewfather's interface, providing a systematic approach to managing the brewing process from planning to completion.

## 🔄 Batch Phases

The system tracks batches through five phases. Packaging is not a phase:
kegging or bottling is the step from fermentation into conditioning, and the
beer conditions in the keg or the bottle.

### 1. **Planning** 📋
- Recipe overview with stats (ABV, IBU, OG, FG, Color)
- Equipment profile and water calculations  
- Ingredient checklist and inventory status
- Pre-brew preparation and scheduling
- Printable brew sheet generation

### 2. **Brew Day** 🔥
- Interactive brewing interface with timers
- Measured values tracking (pH, gravity, volumes)
- Mash profile with temperature monitoring
- Hop schedule with addition timeline
- Real-time brew log and notes
- Step-by-step brewing checklist

### 3. **Fermentation** 🧪
- Gravity and temperature tracking
- Fermentation progress charts
- Sensor integration (Tilt, iSpindel support)
- The fermentation plan, with its dry hop and cold crash steps
- Daily readings and logs
- A move to secondary is a timeline note (an action) or a "Secondary" step
  in the fermentation plan
- **Keg or bottle it**: records how the beer was packaged and moves the batch
  into conditioning. **Move to conditioning** moves it now and leaves the
  record for later.

### 4. **Conditioning** 🍾
- One header: the day of conditioning, kegs or bottles, the target
  temperature and pressure, the latest reading, and the estimated
  carbonation as a keg that fills up
- Trend: temperature and pressure added by hand since packaging, their
  targets, and the estimated carbonation curve up to the day it should be
  ready (an estimate: nothing measures the CO2 in a keg)
- Readings and Notes: those since conditioning started
- Setup: the packaging record, the dates and notes, and
  - Kegs: the carbonation guide (regulator pressure and keg temperature)
  - Bottles: the priming record, and when to chill one and test it
  - With no packaging record yet: "How did you package it? Kegs / Bottles"
- **Finish** moves the batch to complete

### 5. **Completed** ✅
- Final beer evaluation
- The packaging record
- Tasting notes and ratings
- Batch archival

## 🖥️ User Interface

### Batch Detail Page (`/batches/[id]`)

The main batch detail page provides:

- **Phase Navigation**: Visual timeline showing current phase and progress
- **Phase-Specific Content**: Dynamic interface based on current batch status
- **Quick Actions**: Add readings, notes, generate brew sheets
- **Real-time Updates**: Live data from connected sensors

### Phase Components

Each phase has its own specialized component:

- `BatchPlanningPhase.vue` - Recipe overview and preparation
- `BatchBrewingPhase.vue` - Interactive brew day interface  
- `BatchFermentationPhase.vue` - Fermentation tracking and charts
- `BatchConditioningPhase.vue` - Conditioning in the keg or the bottle
- `BatchCompletedPhase.vue` - Final evaluation and archival

## 📊 Data Tracking

### Measurements
- **Gravity readings** (SG/°P)
- **Temperature** (mash, fermentation, conditioning)
- **pH levels** (mash, wort, beer)
- **Volume measurements** (pre-boil, post-boil, fermenter)

### Calculated Values
- **ABV percentage** (from OG/FG)
- **Attenuation percentage**
- **Brewhouse efficiency**
- **Color (SRM/EBC)**
- **Bitterness (IBU)**

### Logs and Notes
- **Timestamped brew log** entries
- **Process notes** and observations
- **Recipe modifications** and adjustments
- **Tasting notes** and evaluations

## 🔌 Sensor Integration

The system supports various brewing sensors:

### Supported Devices
- **Tilt Hydrometer** - Gravity and temperature
- **iSpindel** - DIY gravity sensor
- **Brewbot sensors** - Multiple parameter monitoring
- **Manual entry** - For any measurement

### Real-time Monitoring
- Automatic data collection from connected devices
- Live charts and trend analysis
- Alerts for out-of-range conditions
- Historical data export

## 🎯 Sample Data

The system includes comprehensive sample data demonstrating all phases:

### Sample Batches
1. **Batch #33** - Planning phase (Black Citrus IPA)
2. **Batch #1** - Brew day phase (5 Yeast Experimental NEIPA)  
3. **Batch #47** - Primary fermentation (American Pale Ale)
4. **Batch #45** - Conditioning (Sample Blonde Ale)
5. **Batch #44** - Packaged (Belgian Tripel)
6. **Batch #43** - Completed (Imperial Stout)

### Loading Sample Data

The development sample dataset (recipes, profiles, inventory and a few batches)
comes from `services/backend/seed_data.py`:

```bash
cd services/backend
python seed_data.py
```

## 🚀 Getting Started

### Prerequisites
- HoppyBrew backend running on `http://localhost:8000`
- HoppyBrew frontend running on `http://localhost:3000`

### Demo Workflow

1. **Start with Planning**: Visit Batch #33 to see recipe planning
2. **Active Brewing**: Check Batch #1 for brew day interface
3. **Monitor Fermentation**: View Batch #47 for active fermentation
4. **Track Progress**: See how batches progress through phases

### Key Features to Test

- **Phase Navigation**: Click through different phases
- **Add Readings**: Record gravity and temperature
- **Brew Day Timer**: Use the boil timer and hop schedule
- **Charts**: View fermentation progress graphs
- **Notes**: Add brewing observations and notes

## 🔧 Technical Implementation

### Frontend Components
```
components/batch/
├── BatchPhaseNavigation.vue    # Phase timeline and navigation
├── BatchPlanningPhase.vue      # Planning interface
├── BatchBrewingPhase.vue       # Brew day interface
├── BatchFermentationPhase.vue  # Fermentation tracking
├── BatchConditioningPhase.vue  # Conditioning phase (kegs or bottles)
├── BatchPackagingSheet.vue     # Keg or bottle it: the packaging record
├── BatchCompletedPhase.vue     # Completion interface
├── BatchEditDialog.vue         # Batch editing
└── BatchAnnotationDialog.vue   # A timeline note (header menu, Brew Log, fermentation chart)
```

### Backend Integration
- RESTful API endpoints for batch CRUD operations
- Batch status transitions and workflow management
- Reading storage and retrieval
- Sensor data integration endpoints

### Data Models
```typescript
interface Batch {
  id: string
  recipe_id: string
  batch_name: string
  batch_number: number
  batch_size: number
  status: BatchStatus
  brew_date?: string
  fermentation_start_date?: string
  packaging_date?: string
  completion_date?: string
  og?: number
  fg?: number
  abv?: number
  notes?: string
}

type BatchStatus =
  | 'planning'
  | 'brewing'
  | 'fermenting'
  | 'conditioning'
  | 'packaging' // legacy: nothing moves into it
  | 'complete'
  | 'archived'
```

## 📱 Mobile Responsive

The interface is fully responsive and optimized for:
- **Desktop**: Full feature access with multiple columns
- **Tablet**: Optimized layout for brew day use
- **Mobile**: Essential features for monitoring on-the-go

## 🎨 Design Inspiration

This implementation closely follows Brewfather's proven interface design:
- Clean, professional layout
- Clear phase progression
- Intuitive navigation
- Data-rich dashboards
- Mobile-first responsive design

The goal is to provide brewers with a familiar, professional-grade brewing management experience that scales from homebrew to commercial operations.