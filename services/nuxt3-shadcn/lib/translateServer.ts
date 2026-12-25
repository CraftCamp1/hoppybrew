/**
 * What the server says, in the chosen language.
 *
 * The server writes English and does not know a browser's language. So its
 * sentences are listed here as it writes them, with `{0}` for its values, and
 * looked up when they are shown. One that is not listed stays English.
 * `test/build/serverTexts.spec.ts` holds the list to the backend's source.
 */
import { tx } from './translate'

const LAST_READING = 'Last reading {0}. Check the battery and the Wi-Fi.'

/** Longer ones first where two could match: the first match is used. */
export const SERVER_TEXTS: readonly string[] = [
  // The dashboard's "Needs attention" (modules/dashboard_summary.py)
  '{0} has stopped reporting',
  LAST_READING,
  '{0} min ago',
  '{0} h ago',
  '{0} days ago',
  'never',
  '{0}: {1} °C above plan',
  '{0}: {1} °C below plan',
  '{0} °C measured, target {1} °C ({2}).',
  '{0} °C measured, target {1} °C.',
  '{0}: battery low',
  '{0} V (below {1} V). Charge it at the next chance.',
  '{0}: a reading looks off',
  'Gravity jumped from {0} to {1} between two readings. Was the hydrometer moved? Exclude or delete the reading if so.',
  '{0:t} is overdue',
  '{0:t} is due today',
  '{0} · planned {1}',
  "{0} is still '{1:t}'",
  'planned for {0}, {1} days ago. Move it on, or archive it if it is finished.',
  'brewed {0}, {1} days ago. Move it on, or archive it if it is finished.',
  '{0} stock items expiring within 30 days',
  '{0} stock item expiring within 30 days',
  'Use them in the next brew or plan around them.',
  // The notifications one can choose (modules/ntfy_notify.py)
  'Mash complete',
  'Start heating sparge water',
  'Boil additions (hops, finings, ...)',
  'Boil complete',
  'A hydrometer stopped reporting',
  // Spending, by group (modules/spending_service.py)
  'Ingredients',
  'Equipment',
  'Packaging',
  'Shipping and fees',
  'Discounts and refunds',
  'Other',
  // Refusals, by subject
  'Could not validate credentials',
  'Inactive user',
  'Not enough permissions',
  'Not authenticated',
  'Username already registered',
  'Email already registered',
  'This account has been deactivated. Ask an administrator to turn it back on.',
  'You cannot delete the account you are signed in with. Ask another administrator to delete it.',
  '{0} owns {1}. Reassign them to another user first, or deactivate this account instead of deleting it.',
  'Enter your current password to choose a new one.',
  'Your current password is not correct.',
  'You are signed in as somebody else.',
  'Internal server error',
  'Please try again.',
  'Batch not found',
  'Recipe not found',
  'Task not found',
  'Note not found',
  'User not found',
  'Product not found',
  'Supplier not found',
  'Device not found',
  'Attachment not found',
  'Fermentation reading not found',
  'Question not found',
  'Water profile not found',
  'Equipment profile not found',
  'Reference not found',
  "Water profile with name '{0}' already exists",
  "Equipment profile with name '{0}' already exists",
  'Cannot update default profiles. Duplicate the profile to make changes.',
  'Cannot delete default profiles',
  "No recommended water target for style '{0}'",
  'Provided file is not a Brewfather export',
  'Provided file is not valid JSON',
  'No valid recipes found',
  'No valid recipes could be parsed from XML',
  "File type '{0}' not allowed. Allowed types: {1}",
  "File type '{0}' not allowed",
  'File not found on disk',
  'Failed to save file',
  'File too large. The maximum size is {0}.',
  'Request too large. The maximum size is {0}.',
  'This device has no reading with a tilt yet. Enter the tilt by hand.',
  'The newest reading has a tilt of {0} degrees: the device was lying flat, not floating. Float it and wait for a new reading.',
  'The note ends before it starts',
  "HoppyBrew keeps this note's time, fermenter and title in step with the batch; only its text can be changed",
  'The window ends before it starts',
  'That fermenter already has a reading at this exact time',
  'No readings selected',
  'Some of those readings do not belong to this batch',
  'Set a server and a topic before switching notifications on.',
  'Save a server and a topic first.',
  'The ntfy server must be an http:// or https:// address.',
  'The ntfy server address has no host.',
  'Put the access token in the token field, not in the server address.',
  "A topic is 1-64 letters, digits, '-' or '_' (ntfy's own rule).",
  'The polynomial is empty.',
  'The polynomial has a coefficient that is not a number.',
  'Tilt {0} is outside 0-90 degrees.',
  'Add at least one point: a tilt and the gravity it should read.',
  'Two points have the same tilt. Each point must be at a different gravity (e.g. plain water and the wort).',
  'These points cannot be fitted; spread the tilts further apart.',
  'The Brewfather URL has to start with http:// or https://',
  "The URL is missing its id. It should end with ?id= followed by the logging id from Brewfather's settings page.",
  'Give your version a name.',
  'This photo is in the HEIC format, which HoppyBrew cannot read. Save it as JPEG and add it again. On an iPhone: Settings, Camera, Formats, Most Compatible.',
  'This file is not a photo. Choose a JPEG, PNG or WebP picture.',
  'This photo is too large. The limit is {0} megapixels.',
  'This photo is damaged or incomplete and could not be read.',
  'This is the copy a batch was brewed from. Share the recipe it came from instead.',
  'Give a target gravity or a target ABV, one of the two.',
  'A target gravity needs the gravity of the juice.',
  'The target is not above the gravity the cider has now.',
  'The juice is not sweeter than the target: no amount of it gets there.',
  'This needs the measured OG of the batch, above the gravity before.',
  'The target is not below the ABV the cider has now: juice can only thin it.',
  'The grain bill needs at least one malt with a weight (sugars, extracts and acidulated malt alone do not make a mash).',
  'This item is cancelled. Put it back to wanted first; it cannot be set to {0} directly.',
  'Choose a provider first.',
  'Choose a model first.',
  'Enter the address of the AI server first.',
  'Enter the key first.',
  'That is not a key. Paste it without spaces or line breaks.',
  'That is not the name of a model.',
  'Write a question first.',
  'The AI provider has changed. Look again at who receives your photos.',
  'Say first that your photos may go to {0}.',
]

const PLACE = /\{\d+(?::t)?\}/

/** The texts with values in them, each as the pattern that finds them again. */
let patterns: { text: string; pattern: RegExp }[] | null = null
const patternsOf = () =>
  (patterns ??= SERVER_TEXTS.filter((text) => PLACE.test(text)).map((text) => ({
    text,
    pattern: new RegExp(
      `^${text
        .split(new RegExp(PLACE, 'g'))
        .map((part) => part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
        .join('(.+?)')}$`
    ),
  })))

/** A sentence of the server's, in the chosen language; as it is when unknown. */
export const fromServer = (said: string): string => {
  if (SERVER_TEXTS.includes(said)) return tx(said)
  for (const { text, pattern } of patternsOf()) {
    const values = pattern.exec(said)?.slice(1)
    if (!values) continue
    // Only the reading age is itself a server message. Names are user input.
    return tx(text, text === LAST_READING ? values.map(fromServer) : values)
  }
  return said
}
