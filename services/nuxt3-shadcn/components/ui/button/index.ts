import { type VariantProps, cva } from 'class-variance-authority'

export { default as Button } from './Button.vue'

// `pointer-coarse:` (tailwind.config.js) gives every button a 40x40 minimum
// tap target on a touch screen (#180), however small a caller makes it
// (`size="sm"`, `h-6 w-6` icon buttons). min-* rather than h-/w- so it beats a
// caller's own height without tailwind-merge dropping either; a mouse pointer
// keeps the desktop sizes unchanged.
export const buttonVariants = cva(
  'pointer-coarse:min-h-10 pointer-coarse:min-w-10 inline-flex items-center justify-center whitespace-nowrap rounded-md text-ha-sm font-medium ring-offset-background transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50',
  {
    variants: {
      variant: {
        default: 'bg-primary text-primary-foreground hover:bg-primary/90',
        destructive:
          'bg-destructive text-destructive-foreground hover:bg-destructive/90',
        outline:
          'border border-border bg-card shadow-sm dark:bg-secondary dark:shadow-none hover:bg-accent dark:hover:bg-accent hover:text-accent-foreground',
        secondary:
          'bg-secondary text-secondary-foreground hover:bg-secondary/80',
        ghost: 'hover:bg-accent hover:text-accent-foreground',
        link: 'text-primary underline-offset-4 hover:underline',
      },
      size: {
        default: 'h-10 px-ha-sm py-ha-xs',
        sm: 'h-9 rounded-md px-ha-xs',
        lg: 'h-11 rounded-md px-ha-md',
        icon: 'h-10 w-10',
      },
    },
    defaultVariants: {
      variant: 'default',
      size: 'default',
    },
  }
)

export type ButtonVariants = VariantProps<typeof buttonVariants>
