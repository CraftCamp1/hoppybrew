/**
 * What yeasts give, by family.
 *
 * A strain is found by its lab's code, its name, or the family's name. The
 * special families are above the general ones: "Belgian wit" before
 * "Belgian". Product codes are facts, the grouping and the amounts are ours
 * (docs/expected-flavours.md). A yeast that fits nothing is unknown: its
 * `type` ("Ale") says too little to go on.
 */
export interface YeastFamily {
  aliases: readonly string[]
  /** Amounts on the scale of `strength.ts`. */
  gives: Readonly<Partial<Record<string, number>>>
  /** Multipliers in a cool or a warm fermentation. */
  cool?: { below: number; times: Readonly<Partial<Record<string, number>>> }
  warm?: { above: number; times: Readonly<Partial<Record<string, number>>> }
  /** Flavours only a warm fermentation gives. */
  whenWarm?: { above: number; gives: Readonly<Partial<Record<string, number>>> }
  /** It makes neither banana nor clove, so finding them says something. */
  clean?: true
}

export const YEAST_FAMILIES: readonly YeastFamily[] = [
  {
    // Souring yeasts and bacteria.
    aliases: ['philly sour', 'lachancea'],
    gives: { tart: 5, 'ripe-apple': 1.6, peach: 1 },
  },
  {
    aliases: ['lactobacillus', 'lacto', 'plantarum', 'sour pitch', 'sour batch kidz', 'helveticus', 'wlp672', 'wlp677', 'wlp693', '5335', '5223', 'oyl 605', 'lactobacillus blend', 'kettle sour', 'souring culture', 'yoghurt', 'yogurt', 'berliner', 'wlp630', '3191'],
    gives: { tart: 7 },
  },
  {
    aliases: ['roeselare', 'lambic', 'gueuze', 'bug county', 'flemish', 'flanders', 'wlp655', 'wlp665', '3763', '3278', 'sour mix', 'sour blend', 'sour solera', 'melange', 'mixed culture'],
    gives: { tart: 6, farmyard: 4, 'red-fruit': 0.8 },
  },
  { aliases: ['wlp644', 'saccharomyces trois', 'sacch trois', 'saccharomyces bruxellensis trois'], gives: { tropical: 2.4, pepper: 0.7 } },
  {
    aliases: ['claussenii', 'wlp645', 'trois', 'wlp648', 'anomalus'],
    gives: { tropical: 2.4, farmyard: 1.4 },
  },
  {
    aliases: ['brett', 'brettanomyces', 'bruxellensis', 'lambicus', 'wlp650', 'wlp653', '5112', '5526', 'drie'],
    gives: { farmyard: 4, tropical: 1 },
  },
  {
    aliases: ['voss', 'oyl 061'],
    gives: { orange: 3 },
  },
  {
    aliases: ['lutra', 'opshaug', 'oyl 071', 'wlp518'],
    gives: { orange: 0.6 },
    clean: true,
  },
  {
    aliases: ['hornindal', 'oyl 091', 'ebbegarden', 'stranda', 'framgarden', 'arset'],
    gives: { tropical: 3, orange: 1.4 },
  },
  { aliases: ['kveik', 'espe', 'laerdal', 'skare'], gives: { orange: 1.8, tropical: 0.8 } },

  // --- Clove and banana -----------------------------------------------------------
  {
    aliases: ['wb 06', 'wb06'],
    gives: { banana: 2.2, clove: 3, bubblegum: 0.6 },
    cool: { below: 18, times: { banana: 0.4, clove: 1.5 } },
    warm: { above: 21, times: { banana: 1.6, clove: 0.6 } },
  },
  {
    aliases: [
      'hefeweizen', 'weizen', 'weissbier', 'weihenstephan weizen', 'weihenstephaner weizen', 'bavarian wheat', 'german wheat', 'munich classic', 'lalbrew munich',
      '3068', '3638', '3056', '3333', 'wlp300', 'wlp351', 'wlp380', 'm20', 'g01', 'oyl 021', 'stefon',
    ],
    gives: { banana: 4, clove: 3.6, bubblegum: 1 },
    cool: { below: 18, times: { banana: 0.4, clove: 1.8 } },
    warm: { above: 21, times: { banana: 1.8, clove: 0.5 } },
  },
  {
    aliases: ['wit', 'witbier', 'belgian wit', 'belgian wheat', 'forbidden fruit', 'm21', '3944', '3942', '3463', 'wlp400', 'wlp410', 'b44', 'whiteout'],
    gives: { clove: 2.4, pepper: 1.2, 'ripe-apple': 1.2 },
  },
  {
    aliases: ['saison', 'belle saison', 'farmhouse', 'be 134', 'm29', '3711', '3724', '3725', '3726', 'wlp565', 'wlp566', 'wlp568', 'wlp590', 'wlp585', 'rustic', 'napoleon', 'b56', 'b64'],
    gives: { pepper: 4, clove: 1.4, orange: 1.4, 'ripe-apple': 1 },
  },
  {
    aliases: ['t 58', 't58'],
    gives: { pepper: 3, clove: 2.2, banana: 1.4 },
    warm: { above: 22, times: { banana: 1.6 } },
  },
  { aliases: ['s 33', 's33'], gives: { 'ripe-apple': 2, pepper: 0.6 } },
  {
    aliases: [
      'belgian', 'abbey', 'abbaye', 'trappist', 'monastery', 'tripel', 'dubbel', 'ardennes', 'chimay', 'westmalle', 'rochefort', 'duvel', 'golden strong', 'be 256', 'm31', 'm41', 'm47',
      '1214', '1388', '3538', 'leuven', 'bastogne', 'orval', '1762', '3522', '3787', '3739', 'wlp500', 'wlp510', 'wlp530', 'wlp540', 'wlp550', 'wlp570', 'wlp575', 'triple double', 'gnome', 'b45', 'b48', 'b63',
    ],
    gives: { 'ripe-apple': 2.6, pepper: 2.4, clove: 1.5, banana: 1.2, orange: 1, bubblegum: 0.7 },
    cool: { below: 18, times: { banana: 0.5, bubblegum: 0.5 } },
    warm: { above: 23, times: { banana: 2, bubblegum: 1.8, 'ripe-apple': 1.3 } },
  },

  // --- Cider and wine ---------------------------------------------------------------------
  {
    aliases: ['71b', 'm02', 'cote des blancs', 'k1v', 'd47', 'as 2', 'tf 6', 'wlp775', '4766', '4184', '4783', 'cider house select', 'qa23', 'cotes des blancs', 'sweet mead'],
    gives: { 'ripe-apple': 1.8 },
    clean: true,
  },
  {
    aliases: ['cider', 'wine', 'champagne', 'ec 1118', 'ec1118', 'prise de mousse', 'pasteur', 'premier', 'ab 1', 'ac 4', 'dv10', 'safcider', 'wlp715', '4021', 'mead', 'montrachet', 'bc s103', 'cbc 1', 'f 2'],
    gives: {},
    clean: true,
  },

  // --- Lager and the clean German ales ------------------------------------------------
  {
    aliases: ['kolsch', 'koelsch', 'koln', 'altbier', 'alt', 'k 97', 'k97', '2565', '2575', '1007', '1010', 'wlp029', 'wlp003', 'wlp036', 'g02', 'g03', 'german ale', 'kaiser', 'dieter'],
    gives: { 'ripe-apple': 0.9 },
    clean: true,
  },
  {
    aliases: [
      'lager', 'lagers', 'helles', 'oktoberfest', 'pilsner', 'pilsen', 'pils', 'bock', 'saflager', 'w 34 70', '34 70', 'w34 70', 's 189', 's189', 's 23', 's23', 'diamond', 'novalager', 'm54', 'm76', 'm84', 'urquell',
      '2000', '2001', '2007', '2035', '2112', '2124', '2206', '2278', '2308', '2352', '2487', '2633', 'wlp800', 'wlp802', 'wlp810', 'wlp820', 'wlp830', 'wlp833', 'wlp838', 'wlp840', 'wlp850', 'wlp860', 'wlp940', 'l05', 'l13', 'l17', 'l28', 'urkel',
    ],
    gives: {},
    whenWarm: { above: 18, gives: { 'ripe-apple': 1 } },
    clean: true,
  },

  // --- Fruity ales ------------------------------------------------------------------------
  {
    aliases: ['vermont', 'conan', 'burlington', 'barbarian', 'new england', 'verdant', 'dipa', 'gy054', 'wlp095', 'wlp4000', 'a04', 'oyl 052', 'american east coast'],
    gives: { peach: 2.2, orange: 0.8 },
  },
  {
    aliases: ['london iii', 'london ale iii', 'london fog', '1318', 'wlp066', 'a38', 'oyl 011', 'british ale v', 's 04 neipa'],
    gives: { 'ripe-apple': 1.6, peach: 1.2 },
  },
  {
    aliases: [
      'english', 'british', 'london', 'esb', 'burton', 'irish', 'scottish', 'whitbread', 'windsor', 'ringwood', 'thames', 'yorkshire', 'northumbria', 's 04', 's04', 'm15', 'm36', 'm42', 'dry english', 'east midlands',
      '1028', '1084', '1098', '1099', '1187', '1275', '1335', '1469', '1728', '1882', '1968', '1026', 'wlp002', 'wlp004', 'wlp005', 'wlp006', 'wlp007', 'wlp013', 'wlp017', 'wlp022', 'wlp023', 'wlp026', 'wlp028', 'wlp037', 'wlp039', 'a01', 'a09', 'a10',
    ],
    gives: { 'ripe-apple': 1.7 },
    warm: { above: 21, times: { 'ripe-apple': 1.7 } },
  },

  // --- Clean ales -------------------------------------------------------------------------
  {
    aliases: [
      'us 05', 'us05', 's 05', 'chico', 'california', 'american', 'west coast', 'east coast ale', 'bry 97', 'nottingham', 'flagship', 'm44', '1056', '1272', '1450', '1764', 'wlp001', 'wlp008', 'wlp041', 'wlp051', 'wlp060', 'wlp080', 'wlp090', 'san diego', 'a07', 'a15', 'oyl 004', 'oyl 006', 'cellar science cali', 'cali', 'pacman', 'denny s favorite', 'cream ale',
    ],
    gives: {},
    whenWarm: { above: 23, gives: { 'ripe-apple': 1 } },
    clean: true,
  },
]
