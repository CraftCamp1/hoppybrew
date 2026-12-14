/**
 * Fixed lists for the two specs that answer the list endpoints themselves
 * (recipes.spec.ts, equipment.spec.ts), in the shape the API returns them.
 */

export interface RecipeFixture {
  id: number
  name: string
  type: string
  brewer: string
  batch_size: number
  boil_size: number
  boil_time: number
  efficiency: number
  abv: number
  ibu: number
  est_color: number
  og: number
  est_og: number
  style: { id: number; name: string } | null
  hops: never[]
  fermentables: never[]
  yeasts: never[]
  miscs: never[]
}

export interface EquipmentFixture {
  id: number
  name: string
  description: string
  version: string
  max_volume: number
  tun_volume: number
  trub_chiller_loss: number
  lauter_deadspace: number
  top_up_water: number
  top_up_kettle: number
  hop_utilization: number
  evap_rate: number
  calc_boil_volume: boolean
}

const recipe = (
  id: number,
  name: string,
  type: string,
  brewer: string,
  style: string,
  abv: number
): RecipeFixture => ({
  id,
  name,
  type,
  brewer,
  batch_size: 20,
  boil_size: 25,
  boil_time: 60,
  efficiency: 72,
  abv,
  ibu: 30,
  est_color: 12,
  og: 1.05,
  est_og: 1.05,
  style: { id, name: style },
  hops: [],
  fermentables: [],
  yeasts: [],
  miscs: [],
})

export const recipeFixtures: RecipeFixture[] = [
  recipe(9001, 'West Coast IPA', 'All Grain', 'Alex Brewer', 'American IPA', 6.5),
  recipe(9002, 'Vienna Lager', 'All Grain', 'Jamie Cellar', 'Vienna Lager', 5.0),
  recipe(9003, 'Midnight Stout', 'Extract', 'Morgan Dark', 'Irish Stout', 4.5),
]

export const equipmentFixtures: EquipmentFixture[] = [
  {
    id: 9101,
    name: 'Brewzilla 65L System',
    description: 'Large batch electric system with recirculation',
    version: 'v2.1',
    max_volume: 65,
    tun_volume: 34,
    trub_chiller_loss: 1.2,
    lauter_deadspace: 2.2,
    top_up_water: 0,
    top_up_kettle: 0,
    hop_utilization: 96,
    evap_rate: 8,
    calc_boil_volume: true,
  },
  {
    id: 9102,
    name: 'Anvil Foundry 10.5',
    description: 'Compact electric kettle for experimental batches',
    version: 'v1.5',
    max_volume: 40,
    tun_volume: 18,
    trub_chiller_loss: 0.8,
    lauter_deadspace: 1.5,
    top_up_water: 0,
    top_up_kettle: 0,
    hop_utilization: 92,
    evap_rate: 6,
    calc_boil_volume: true,
  },
]
