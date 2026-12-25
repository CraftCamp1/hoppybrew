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
    background: '#ebf3fa',
    card: '#ffffff',
    border: '#c3d5e6',
    input: '#6f869d',
    foreground: '#0e1a27',
    mutedForeground: '#435669',
    primary: '#ffc21f',
    primaryText: '#845c00',
    here: '#f28a17',
    hereText: '#97510a',
    good: '#1f7d37',
    goodText: '#1c7131',
    warn: '#b84a0c',
    bad: '#b5261e',
    badText: '#9f251e',
    neutral: '#53687d',
    neutralText: '#516679',
    stagePlanning: '#1c4fa6',
    stageBrewing: '#c24e08',
    stageFermenting: '#9322e6',
    stageConditioning: '#0a8f9c',
    stagePackaging: '#7d5a1c',
    stageComplete: '#1a4a10',
    malt: '#b27a00',
    hop: '#3b6606',
    yeast: '#8427ad',
    water: '#2f7bdc',
    waterText: '#2362b5',
    extra: '#cf2a6c',
    temperature: '#cc2c50',
    ph: '#0d7a5a',
  },
  dark: {
    background: '#0a1420',
    card: '#12212f',
    border: '#294660',
    input: '#5f7c97',
    foreground: '#f3f8fd',
    mutedForeground: '#a9bdd0',
    primary: '#ffc933',
    primaryText: '#ffc933',
    here: '#ff9d2e',
    hereText: '#ff9d2e',
    good: '#5fdc78',
    goodText: '#5fdc78',
    warn: '#ffa04a',
    bad: '#ff8278',
    badText: '#ff8c87',
    neutral: '#8ea3b8',
    neutralText: '#9eabc0',
    stagePlanning: '#c5d8fa',
    stageBrewing: '#fd8045',
    stageFermenting: '#a673fb',
    stageConditioning: '#2fbacd',
    stagePackaging: '#ffe3a1',
    stageComplete: '#8be24e',
    malt: '#f2a82f',
    hop: '#b2f272',
    yeast: '#b06ff2',
    water: '#6fb6ff',
    waterText: '#6fb6ff',
    extra: '#f8598f',
    temperature: '#ff6078',
    ph: '#8ff5c6',
  },
} as const

export type PaletteColour = keyof (typeof PALETTE)['light']

/** The palette of the theme that is showing. */
export const palette = (dark: boolean): Record<PaletteColour, string> =>
  PALETTE[dark ? 'dark' : 'light']

/** `#rrggbb` with an opacity, for the places ECharts has no opacity option. */
export const withOpacity = (hex: string, opacity: number): string =>
  `rgba(${[1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(', ')}, ${opacity})`
