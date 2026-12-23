/**
 * Made-up beers and ciders to hold the rules of "which flavours to expect"
 * against what a brewer would expect of them (docs/expected-flavours.md).
 */
import type { FlavourInput } from '@/lib/flavours/expected'

const beer = (input: Partial<FlavourInput>): FlavourInput => ({ beverageType: 'beer', litres: 20, fermentables: [], hops: [], yeasts: [], additions: [], ...input })
const malt = (name: string, amount: number, colour: number) => ({ name, amount, colour, type: 'Grain' })
const boil = (name: string, grams: number, minutes: number) => ({ name, grams, minutes, use: 'Boil' })
const dry = (name: string, grams: number) => ({ name, grams, minutes: 4, use: 'Dry Hop' })

export const PALE_ALE = beer({
  litres: 50, og: 1.055, fg: 1.012, abv: 5.6, ibu: 42, fermentationTemperature: 19,
  fermentables: [malt('Pale ale malt', 6.6, 3.5), malt('Pilsner malt', 4, 1.8), malt('Caramel malt 60', 1.3, 45), malt('Caramel malt 30', 0.8, 28), malt('Munich malt', 1.1, 8)],
  hops: [boil('Magnum', 38, 60), boil('Magnum', 38, 15), boil('Centennial', 100, 10), boil('Simcoe', 100, 5), boil('Citra 2020', 200, 1)],
  yeasts: [{ name: 'Clean American ale' }],
})
export const HEFEWEIZEN = beer({
  og: 1.05, fg: 1.012, abv: 5, ibu: 13,
  fermentables: [malt('Wheat malt', 2.6, 2), malt('Pilsner malt', 2, 1.8)],
  hops: [boil('Hallertauer Mittelfrüh', 20, 60)],
  yeasts: [{ name: 'Weihenstephan Weizen', laboratory: 'Wyeast', productId: '3068' }],
})
export const DRY_STOUT = beer({
  og: 1.042, fg: 1.009, abv: 4.3, ibu: 36, fermentationTemperature: 18,
  fermentables: [malt('Pale ale malt', 2.8, 3.5), malt('Flaked barley', 0.8, 2), malt('Roasted barley', 0.4, 550)],
  hops: [boil('East Kent Goldings', 45, 60)],
  yeasts: [{ name: 'Irish Ale', productId: '1084' }],
})
export const TRIPEL = beer({
  og: 1.08, fg: 1.01, abv: 9.2, ibu: 32, fermentationTemperature: 21,
  fermentables: [malt('Pilsner malt', 5.6, 1.8), malt('Aromatic malt', 0.1, 20), { name: 'Table sugar (sucrose)', amount: 1, type: 'Sugar', colour: 0 }],
  hops: [boil('Styrian Golding (Savinjski)', 45, 60), boil('Saaz', 20, 10)],
  yeasts: [{ name: 'Trappist High Gravity', productId: '3787' }],
})
export const PILSNER = beer({
  og: 1.047, fg: 1.009, abv: 5, ibu: 36, fermentationTemperature: 10,
  fermentables: [malt('Pilsner malt', 4.5, 1.8), malt('Carapils', 0.2, 2)],
  hops: [boil('Hallertau Magnum', 15, 60), boil('Saaz', 35, 10), boil('Saaz', 40, 0)],
  yeasts: [{ name: 'SafLager W-34/70' }],
})
export const KETTLE_SOUR = beer({
  og: 1.036, fg: 1.007, abv: 3.8, ibu: 5, fermentationTemperature: 19,
  fermentables: [malt('Pilsner malt', 1.8, 1.8), malt('Wheat malt', 1.8, 2)],
  hops: [boil('Hallertau Mittelfrueh', 8, 10)],
  yeasts: [{ name: 'SafAle US-05' }],
  additions: [{ name: 'Lactobacillus plantarum', type: 'Other', use: 'Primary', grams: 5 }],
})
export const DRY_CIDER: FlavourInput = {
  beverageType: 'cider', litres: 20, og: 1.048, fg: 0.998, abv: 6.5, hops: [], additions: [{ name: 'Yeast nutrient (for juice)', type: 'Nutrient', grams: 10 }],
  fermentables: [{ name: 'Apple juice (fresh pressed)', type: 'Juice', amount: 20, litres: true }],
  yeasts: [{ name: 'EC-1118' }],
}
export const SWEET_CIDER: FlavourInput = {
  ...DRY_CIDER, fg: 1.016, abv: 5.8,
  fermentables: [
    { name: 'Apple juice (shop-bought, clear)', type: 'Juice', amount: 18, litres: true },
    { name: 'Apple juice (shop-bought, clear)', type: 'Juice', amount: 3, litres: true, afterFermentation: true },
  ],
  additions: [{ name: 'Potassium sorbate (E202)', type: 'Stabiliser', grams: 4 }],
  yeasts: [{ name: 'Mangrove Jack\'s Cider M02' }],
}
export const HAZY_IPA = beer({
  og: 1.062, fg: 1.015, abv: 6.3, ibu: 40, fermentationTemperature: 20,
  fermentables: [malt('Golden Promise', 4.4, 2.5), malt('Flaked oats', 0.9, 1.5), malt('Wheat malt', 0.6, 2)],
  hops: [{ name: 'Citra', grams: 60, use: 'Whirlpool', minutes: 20 }, dry('Mosaic', 80), dry('Citra Cryo', 60)],
  yeasts: [{ name: 'London Ale III', productId: '1318' }],
})
export const WITBIER = beer({
  og: 1.048, fg: 1.01, abv: 5, ibu: 15,
  fermentables: [malt('Pilsner malt', 2.3, 1.8), malt('Flaked wheat', 2, 2)],
  hops: [boil('Saaz', 25, 60)],
  yeasts: [{ name: 'Belgian Witbier', productId: '3944' }],
  additions: [{ name: 'Coriander seed', type: 'Spice', use: 'Boil', grams: 12 }, { name: 'Bitter orange peel', type: 'Spice', use: 'Boil', grams: 16 }],
})
export const DUBBEL = beer({
  og: 1.066, fg: 1.013, abv: 7, ibu: 22, fermentationTemperature: 21,
  fermentables: [malt('Pilsner malt', 4.6, 1.8), malt('Munich malt', 0.6, 8), malt('Special B', 0.25, 150), { name: 'Dark candi syrup', amount: 0.45, type: 'Sugar', colour: 180 }],
  hops: [boil('Styrian Goldings', 35, 60)],
  yeasts: [{ name: 'Belgian abbey ale' }],
})
export const BITTER = beer({
  og: 1.042, fg: 1.011, abv: 4.1, ibu: 32, fermentationTemperature: 19,
  fermentables: [malt('Maris Otter', 3.6, 3), malt('Crystal malt 60L (160 EBC)', 0.3, 80)],
  hops: [boil('Fuggle', 35, 60), boil('East Kent Goldings', 25, 10)],
  yeasts: [{ name: 'SafAle S-04' }],
})
export const MILK_STOUT = beer({
  og: 1.058, fg: 1.022, abv: 4.8, ibu: 26, fermentationTemperature: 19,
  fermentables: [malt('Pale ale malt', 3.8, 3.5), malt('Chocolate malt', 0.35, 420), malt('Crystal malt 80L', 0.35, 108), malt('Roasted barley', 0.15, 550), malt('Flaked oats', 0.4, 1.5), { name: 'Lactose', amount: 0.5, type: 'Sugar', colour: 0 }],
  hops: [boil('Fuggle', 35, 60)],
  yeasts: [{ name: 'Clean American ale' }],
})
export const MUNICH_DUNKEL = beer({
  og: 1.052, fg: 1.013, abv: 5.1, ibu: 22, fermentationTemperature: 10,
  fermentables: [malt('Munich malt, dark', 4.4, 10), malt('Carafa Special II', 0.08, 430)],
  hops: [boil('Hersbrucker', 40, 60)],
  yeasts: [{ name: 'German lager' }],
})

export const BEERS = { PALE_ALE, HEFEWEIZEN, DRY_STOUT, TRIPEL, PILSNER, KETTLE_SOUR, DRY_CIDER, SWEET_CIDER, HAZY_IPA, WITBIER, DUBBEL, BITTER, MILK_STOUT, MUNICH_DUNKEL }
