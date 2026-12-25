/**
 * The theme's colours as plain hex, for the places a CSS variable cannot
 * reach: chart options, SVG attributes and HTML built as a string.
 *
 * Copies of assets/css/tailwind.css (docs/colours.md explains the names);
 * test/theme/palette.spec.ts fails when the two differ. In a template use the
 * Tailwind names instead (`bg-warn`, `text-hop`): they follow the theme on
 * their own.
 */
export const PALETTE = {
  light: {
    background: '#f6eed9',
    card: '#fffdf8',
    border: '#dccba6',
    input: '#947e56',
    foreground: '#2a1d10',
    mutedForeground: '#645438',
    primary: '#e3bd4f',
    primaryText: '#735e25',
    here: '#d98b3f',
    hereText: '#8b5213',
    good: '#4c631e',
    goodText: '#49601b',
    warn: '#9c4520',
    bad: '#a8261b',
    badText: '#9b2217',
    neutral: '#7a6850',
    neutralText: '#6a5841',
    stageBrewing: '#955c40',
    stageFermenting: '#6c3866',
    stageConditioning: '#17738c',
    stagePackaging: '#4a1d12',
    stageComplete: '#43500b',
    malt: '#a38136',
    hop: '#4e5a03',
    yeast: '#77487e',
    water: '#5b86c1',
    waterText: '#355e96',
    extra: '#a84a6c',
    temperature: '#964b47',
    ph: '#4e5a03',
  },
  dark: {
    background: '#130f0b',
    card: '#1d1711',
    border: '#3e3225',
    input: '#7d6b52',
    foreground: '#f4e8d4',
    mutedForeground: '#bfab8e',
    primary: '#e6c35c',
    primaryText: '#e6c35c',
    here: '#d98b3f',
    hereText: '#d98b3f',
    good: '#b3bf70',
    goodText: '#b3bf70',
    warn: '#e08a55',
    bad: '#f58a7e',
    badText: '#f58a7e',
    neutral: '#9d8c74',
    neutralText: '#a99880',
    stageBrewing: '#c07c58',
    stageFermenting: '#ae8dd9',
    stageConditioning: '#3f989a',
    stagePackaging: '#e9dcc3',
    stageComplete: '#92bc6e',
    malt: '#976826',
    hop: '#8fa45a',
    yeast: '#8b5d96',
    water: '#6c9ed8',
    waterText: '#6ea0da',
    extra: '#c9708f',
    temperature: '#d2817e',
    ph: '#a9c878',
  },
} as const

export type PaletteColour = keyof (typeof PALETTE)['light']

/** The palette of the theme that is showing. */
export const palette = (dark: boolean): Record<PaletteColour, string> =>
  PALETTE[dark ? 'dark' : 'light']

/** `#rrggbb` with an opacity, for the places ECharts has no opacity option. */
export const withOpacity = (hex: string, opacity: number): string =>
  `rgba(${[1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(', ')}, ${opacity})`
