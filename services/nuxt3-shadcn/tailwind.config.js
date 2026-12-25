const animate = require('tailwindcss-animate')
const plugin = require('tailwindcss/plugin')

// `pointer-coarse:` -- styles for a finger rather than a mouse (#180). A tap
// target should be at least 40px; a mouse pointer is happy with the denser
// desktop sizes. Keyed on the input device, not the width, so a tablet in
// landscape gets the bigger targets and a narrow desktop window does not, and
// a desktop with a mouse renders exactly as before. Same name and media query
// as Tailwind v4's built-in variant.
const pointerCoarse = plugin(({ addVariant }) => {
  addVariant('pointer-coarse', '@media (pointer: coarse)')
})

// The colours that mean something (assets/css/tailwind.css, docs/colours.md).
// `bg-`, `border-`, `fill-`... read the plain value; `text-` reads the `-text`
// one, which is readable as words; `text-x-foreground` is the label on a solid
// `bg-x`.
const MEANINGS = [
  'good',
  'warn',
  'bad',
  'neutral',
  'stage-planning',
  'stage-brewing',
  'stage-fermenting',
  'stage-conditioning',
  'stage-packaging',
  'stage-complete',
  'malt',
  'hop',
  'yeast',
  'water',
  'extra',
  'temperature',
  'ph',
]
const variable = (name) => `hsl(var(--${name}))`
// `<alpha-value>` lets both `bg-warn/10` and `bg-opacity-15` work.
const withAlpha = (name) => `hsl(var(--${name}) / <alpha-value>)`
const meaningColours = Object.fromEntries(
  MEANINGS.map((name) => [
    name,
    { DEFAULT: withAlpha(name), foreground: withAlpha(`${name}-foreground`) },
  ])
)
const meaningTexts = Object.fromEntries(
  MEANINGS.map((name) => [name, { DEFAULT: withAlpha(`${name}-text`) }])
)

/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: ['class'],
  safelist: ['dark'],
  prefix: '',

  theme: {
    container: {
      center: true,
      padding: '2rem',
      screens: {
        '2xl': '1400px',
      },
    },
    extend: {
      colors: {
        ...meaningColours,
        here: { DEFAULT: withAlpha('here') },
        border: 'hsl(var(--border))',
        input: 'hsl(var(--input))',
        ring: 'hsl(var(--ring))',
        background: 'hsl(var(--background))',
        foreground: 'hsl(var(--foreground))',
        primary: {
          DEFAULT: 'hsl(var(--primary))',
          foreground: 'hsl(var(--primary-foreground))',
        },
        secondary: {
          DEFAULT: 'hsl(var(--secondary))',
          foreground: 'hsl(var(--secondary-foreground))',
        },
        destructive: {
          DEFAULT: 'hsl(var(--destructive))',
          foreground: 'hsl(var(--destructive-foreground))',
        },
        muted: {
          DEFAULT: 'hsl(var(--muted))',
          foreground: 'hsl(var(--muted-foreground))',
        },
        accent: {
          DEFAULT: 'hsl(var(--accent))',
          foreground: 'hsl(var(--accent-foreground))',
        },
        popover: {
          DEFAULT: 'hsl(var(--popover))',
          foreground: 'hsl(var(--popover-foreground))',
        },
        card: {
          DEFAULT: 'hsl(var(--card))',
          foreground: 'hsl(var(--card-foreground))',
        },
      },
      // `text-destructive` reads --destructive-text, not --destructive: in the
      // dark theme the button fill is too dark to be read as text (see
      // assets/css/tailwind.css). `bg-`, `border-` and
      // `text-destructive-foreground` are untouched.
      textColor: {
        ...meaningTexts,
        here: { DEFAULT: withAlpha('here-text') },
        // Pils as words would vanish on the light page (1.5:1).
        primary: { DEFAULT: variable('primary-text') },
        destructive: {
          DEFAULT: 'hsl(var(--destructive-text))',
        },
      },
      // The edge of what is chosen, at 3:1 on every surface.
      borderColor: { primary: { DEFAULT: variable('primary-line') } },
      ringColor: { primary: { DEFAULT: variable('primary-line') } },
      boxShadow: {
        sm: '0 1px 2px rgb(var(--shadow-colour) / 0.08), 0 4px 12px rgb(var(--shadow-colour) / 0.06)',
      },
      spacing: {
        'ha-xs': '4px',
        'ha-sm': '8px',
        'ha-md': '16px',
        'ha-lg': '24px',
        'ha-xl': '32px',
      },
      fontSize: {
        'ha-xs': ['0.75rem', { lineHeight: '1rem' }],
        'ha-sm': ['0.875rem', { lineHeight: '1.25rem' }],
        'ha-base': ['1rem', { lineHeight: '1.5rem' }],
        'ha-lg': ['1.125rem', { lineHeight: '1.75rem' }],
        'ha-xl': ['1.25rem', { lineHeight: '1.75rem' }],
        'ha-2xl': ['1.5rem', { lineHeight: '2rem' }],
      },
      borderRadius: {
        xl: 'calc(var(--radius) + 4px)',
        lg: 'var(--radius)',
        md: 'calc(var(--radius) - 2px)',
        sm: 'calc(var(--radius) - 4px)',
      },
      keyframes: {
        'accordion-down': {
          from: { height: 0 },
          to: { height: 'var(--radix-accordion-content-height)' },
        },
        'accordion-up': {
          from: { height: 'var(--radix-accordion-content-height)' },
          to: { height: 0 },
        },
        'collapsible-down': {
          from: { height: 0 },
          to: { height: 'var(--radix-collapsible-content-height)' },
        },
        'collapsible-up': {
          from: { height: 'var(--radix-collapsible-content-height)' },
          to: { height: 0 },
        },
      },
      animation: {
        'accordion-down': 'accordion-down 0.2s ease-out',
        'accordion-up': 'accordion-up 0.2s ease-out',
        'collapsible-down': 'collapsible-down 0.2s ease-in-out',
        'collapsible-up': 'collapsible-up 0.2s ease-in-out',
      },
    },
  },
  plugins: [animate, pointerCoarse],
}
