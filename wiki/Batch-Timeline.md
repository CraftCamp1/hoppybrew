# Batch Timeline Visualization

## Overview

The Batch Timeline feature provides a Gantt-style visualization of all brewing batches, allowing brewers to see their entire brewing schedule at a glance.

## Features

### Visual Timeline

- **Gantt-Style Chart**: Horizontal bars representing each batch across time
- **Color-Coded Status**: Each batch is color-coded based on its current status:
  - 🔵 Planning (Gray)
  - 🟠 Brewing (Orange)
  - 🔵 Fermenting (Blue)
  - 🟣 Conditioning (Purple): kegged or bottled, conditioning in the keg or the bottle
  - ✅ Complete (Green)
  - ⚫ Archived (Gray)

### Interactive Elements

- **Click to Navigate**: Click on any batch bar to view its detailed page
- **Hover Tooltips**: Hover over batches to see:
  - Batch name
  - Current status
  - Brew date
  - Duration in days
  - Batch size
  - Date range

### Filtering Options

The timeline can be filtered by three tabs:

1. **All Batches**: Shows complete brewing history
2. **Active**: Shows only batches in progress (brewing, fermenting, conditioning)
3. **Completed**: Shows finished and archived batches

### Statistics Dashboard

At the top of the timeline page, you'll find quick statistics:

- **Total Batches**: Overall count of all batches
- **Active Batches**: Number of batches currently in progress
- **Completed**: Number of finished batches

## Accessing the Timeline

### From the Batches Page

1. Navigate to the `/batches` page
2. Click the "Timeline" button in the header
3. Or directly visit `/batches/timeline`

### Navigation Flow

```
Dashboard → Batches → Timeline View
                   ↳ List View
                   ↳ Card View
```

## How It Works

### Duration Calculation

The timeline automatically calculates batch durations based on:

- **Start Date**: The brew date (or creation date if brew date not set)
- **Estimated Durations** per stage:
  - Planning: 7 days
  - Brewing: 1 day
  - Fermenting: 14 days
  - Conditioning: 14 days (from the day it is kegged or bottled)
  - Complete: 0 days (fixed point)

For active batches, the timeline extends to the current date if it exceeds the estimated duration.

### Technical Implementation

- **Component**: `BatchGanttTimeline.vue`
- **Chart Library**: none; the bars are plain HTML and Tailwind CSS
- **Page**: `/pages/batches/timeline.vue`
- **State Management**: Uses `useBatches()` composable

## Use Cases

### Production Planning

- Visualize your brewing pipeline
- Identify gaps in the schedule
- Plan new batches to maintain continuous production

### Resource Management

- See which batches are in fermenting stage (fermenter usage)
- Track conditioning batches (kegs on gas, bottles warming)

### Brewing History

- Review completed batches over time
- Analyze brewing frequency patterns
- Track seasonal brewing trends

## Future Enhancements

Potential improvements for the timeline feature:

- [ ] Drag-and-drop to reschedule batches
- [ ] Multi-batch selection for bulk status updates
- [ ] Export timeline as image or PDF
- [ ] Show equipment conflicts (multiple batches needing same equipment)
- [ ] Display target dates vs actual dates
- [ ] Integration with calendar (iCal export)
- [ ] Show fermentation temperature profiles on hover
- [ ] Filter by recipe type or style

## Tips and Best Practices

1. **Regular Updates**: Update batch statuses promptly for accurate timeline
2. **Consistent Brew Dates**: Always set brew dates for better timeline accuracy
3. **Use Filters**: Use the Active tab for daily operations planning
4. **Mobile View**: Timeline is responsive and works on tablets
5. **Click Through**: Use the timeline as a quick navigation tool to batch details

## Troubleshooting

### Timeline Not Loading

- Check that batches are loaded (visit `/batches` first)
- Ensure JavaScript is enabled
- Check browser console for errors

### Incorrect Durations

- Verify brew dates are set correctly on batches
- Check batch status progression (workflow history)

### Performance Issues

- Timeline is optimized for up to 100 concurrent batches
- Consider archiving old batches for better performance

## Related Features

- [Batch Management](./Batch-Management.md)
- [Workflow Status Tracking](./Workflow-Status.md)
- [Dashboard Overview](./Dashboard.md)

## API Endpoints Used

The timeline feature uses these API endpoints:

- `GET /batches` - Fetch all batches
- `GET /batches/{id}` - Navigate to batch details (on click)

No additional backend endpoints required; all calculations are done on the frontend.
