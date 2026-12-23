/** The parts of the Tasting Journal's page: adding, one drink, what waits, a trip's sums. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { ref, shallowRef } from 'vue'
import JournalAdd from '@/components/journal/JournalAdd.vue'
import JournalCard from '@/components/journal/JournalCard.vue'
import JournalPhotoImage from '@/components/journal/JournalPhotoImage.vue'
import JournalSheet from '@/components/journal/JournalSheet.vue'
import JournalStatus from '@/components/journal/JournalStatus.vue'
import JournalTrip from '@/components/journal/JournalTrip.vue'
import { noFields, type JournalEntry } from '@/lib/journal/entries'
import { specGlobals } from '../utils/specGlobals'

const journal = {
  entries: shallowRef<JournalEntry[]>([]), owner: ref<number | null>(7), loaded: ref(true), kept: ref(true), littleSpace: ref(false),
  syncing: ref(false), lastEnd: ref<string | null>('done'), unsaved: shallowRef<any[]>([]), waiting: ref(0),
  sync: vi.fn(), keepUnsaved: vi.fn(), save: vi.fn(), create: vi.fn(), setPhotoKind: vi.fn(), removePhoto: vi.fn(),
  remove: vi.fn(), retry: vi.fn(), waitingPicture: vi.fn(),
}
vi.mock('@/composables/useJournal', () => ({ useJournal: () => journal }))
vi.mock('@/composables/useAiChat', () => ({ useAiChat: () => ({ enabled: ref(false), status: ref({ enabled: false }), loadStatus: vi.fn() }) }))
const markSignedOut = vi.hoisted(() => vi.fn())
vi.mock('@/composables/useCurrentUser', async (original) => ({ ...(await original<object>()), markSignedOut }))

const slot = { template: '<div><slot /></div>' }
const global = {
  stubs: {
    Icon: { props: ['name'], template: '<i :data-icon="name" />' },
    AlertDialog: { props: ['open'], emits: ['update:open'], template: '<div v-if="open"><slot /></div>' },
    AlertDialogContent: slot, AlertDialogHeader: slot, AlertDialogFooter: slot, AlertDialogDescription: slot,
    AlertDialogTitle: { template: '<h2 class="title"><slot /></h2>' }, AlertDialogCancel: { template: '<button><slot /></button>' },
    FlavourPicker: { props: ['modelValue'], emits: ['update:modelValue'], template: '<div data-testid="picker" />' },
  },
}
const drink = (fields: Partial<JournalEntry> = {}): JournalEntry => ({ ...noFields(), id: 'e', photos: [], waiting: false, problem: null, ...fields })
const photo = (id: string, fields = {}) => ({ id, kind: 'other' as const, thumb: null, problem: null, ...fields })
const id = (name: string) => `[data-testid="journal-${name}"]`

let wrapper: VueWrapper<any>
beforeEach(() => {
  URL.createObjectURL = vi.fn(() => 'blob:x')
  URL.revokeObjectURL = vi.fn()
  journal.entries.value = []
  journal.unsaved.value = []
  Object.assign(journal.owner, { value: 7 })
  journal.kept.value = true
  journal.littleSpace.value = false
  journal.syncing.value = false
  journal.lastEnd.value = 'done'
  journal.waiting.value = 0
  for (const mock of Object.values(journal)) if (vi.isMockFunction(mock)) mock.mockReset()
  journal.create.mockResolvedValue('new-id')
})
afterEach(() => {
  wrapper?.unmount()
  vi.useRealTimers()
})

describe('JournalAdd', () => {
  const add = (props = {}) => (wrapper = mount(JournalAdd, { props: { same: null, busy: null, ...props }, global }))
  async function choose(input: string, count: number) {
    const element = wrapper.get(id(input)).element as HTMLInputElement
    const files = Array.from({ length: count }, (_, i) => new File(['x'], `${i}.jpg`))
    Object.defineProperty(element, 'files', { configurable: true, value: files })
    await wrapper.get(id(input)).trigger('change')
    return files
  }

  it('opens the camera, and the photos of the phone several at once', async () => {
    add()
    const camera = wrapper.get(id('camera'))
    expect(camera.attributes()).toMatchObject({ capture: 'environment', accept: 'image/*' })
    expect(wrapper.get(id('album')).attributes()).toHaveProperty('multiple')
    const click = vi.spyOn(camera.element as HTMLInputElement, 'click').mockImplementation(() => {})
    await wrapper.get(id('take')).trigger('click')
    expect(click).toHaveBeenCalledOnce()
    const files = await choose('camera', 1)
    expect(wrapper.emitted('photos')).toEqual([[files, { keep: false, each: false }]])
    expect(wrapper.find(id('same')).exists()).toBe(false)
  })

  it('keeps the place for the next drink there', async () => {
    add({ same: { place: 'Harbour bar', trip: 'Autumn' } })
    expect(wrapper.get(id('same')).text()).toContain('Harbour bar · Autumn')
    vi.spyOn(wrapper.get(id('camera')).element as HTMLInputElement, 'click').mockImplementation(() => {})
    await wrapper.get(id('same')).trigger('click')
    await choose('camera', 1)
    expect(wrapper.emitted('photos')![0][1]).toEqual({ keep: true, each: false })
  })

  it.each([['one', false], ['each', true]])('asks if several photos are one drink: %s', async (answer, each) => {
    add()
    const files = await choose('album', 3)
    expect(wrapper.emitted('photos')).toBeUndefined()
    expect(wrapper.get('.title').text()).toBe('3 photos: one drink?')
    await wrapper.get(id(`ask-${answer}`)).trigger('click')
    expect(wrapper.emitted('photos')).toEqual([[files, { keep: false, each }]])
  })

  it('says what it is doing, and takes no more meanwhile', () => {
    add({ busy: 'Saving photo 2 of 5' })
    expect(wrapper.get(id('take')).text()).toBe('Saving photo 2 of 5')
    expect(wrapper.get(id('take')).attributes()).toHaveProperty('disabled')
  })
})

describe('JournalCard', () => {
  it('says what it is in a line or two', () => {
    wrapper = mount(JournalCard, { global, props: { entry: drink({
      drink_name: 'Pils', brewery: 'Harbour', style: 'German Pils', rating: 80, drink_again: 'yes', waiting: true,
      flavours: ['orange', 'soapy', 'lemon', 'green-apple'].map((key) => ({ key, strength: null })),
    }) } })
    const text = wrapper.text()
    for (const part of ['Pils', 'Harbour · German Pils', '80', '+1']) expect(text).toContain(part)
    expect(wrapper.find(id('card-waiting')).exists()).toBe(true)
  })

  it('has a name when there is none, and the problem before the waiting', () => {
    wrapper = mount(JournalCard, { global, props: { entry: drink({ waiting: true, problem: 'No.', photos: [photo('p')] }) } })
    expect(wrapper.text()).toBe('No name yet')
    expect(wrapper.find(id('card-problem')).exists()).toBe(true)
    expect(wrapper.find(id('card-waiting')).exists()).toBe(false)
  })
})

describe('JournalPhotoImage', () => {
  it('shows it from the phone while it waits, then from the server', async () => {
    wrapper = mount(JournalPhotoImage, { global, props: { photo: photo('p', { thumb: new ArrayBuffer(2) }), alt: 'A' } })
    expect(wrapper.get('img').attributes('src')).toBe('blob:x')
    await wrapper.setProps({ photo: photo('p') })
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:x')
    expect(wrapper.get('img').attributes('src')).toBe('http://localhost:8000/journal/photos/p/thumb')
  })

  it('shows an icon without a connection, and looks again with one', async () => {
    journal.lastEnd.value = 'offline'
    wrapper = mount(JournalPhotoImage, { global, props: { photo: photo('p'), alt: 'A' } })
    await wrapper.get('img').trigger('error')
    expect(wrapper.find('img').exists()).toBe(false)
    journal.lastEnd.value = 'done'
    await flushPromises()
    expect(wrapper.find('img').exists()).toBe(true)
  })
})

describe('JournalStatus', () => {
  const status = () => (wrapper = mount(JournalStatus, { global }))
  const line = () => wrapper.find(id('waiting'))

  it('says nothing when everything is there', () => {
    expect(status().text()).toBe('')
  })

  it.each([
    ['offline', 0, 'No connection. What you add is kept on this phone and uploaded later.'],
    ['offline', 1, 'No connection. 1 drink waits on this phone and will be uploaded later.'],
    ['signed-out', 2, '2 drinks wait on this phone. Sign in to upload.'],
    ['signed-out', 0, 'You are signed out. What you add stays on this phone until you sign in.'],
    ['access-expired', 2, '2 drinks wait on this phone until you sign in again.'],
    ['access-expired', 0, 'What you add stays on this phone until you sign in again.'],
    ['done', 2, '2 drinks wait to be uploaded.'],
  ])('%s with %i waiting', (end, count, says) => {
    journal.lastEnd.value = end
    journal.waiting.value = count
    expect(status().text()).toContain(says)
  })

  it('tries again when asked', async () => {
    journal.lastEnd.value = 'offline'
    await status().get(id('retry')).trigger('click')
    expect(journal.sync).toHaveBeenCalledOnce()
  })

  it('counts apart what was refused, and says when it uploads', async () => {
    journal.entries.value = [drink({ problem: 'No.', waiting: true })]
    journal.waiting.value = 1
    status()
    expect(line().exists()).toBe(false)
    expect(wrapper.get(id('refused')).text()).toBe('1 drink could not be uploaded. Open it to see why.')
    journal.waiting.value = 3
    journal.syncing.value = true
    await flushPromises()
    expect(line().text()).toBe('Uploading. 2 drinks to go.')
  })

  it('brings them back to this page from signing in, and only when asked', async () => {
    specGlobals.useRoute = vi.fn(() => ({ fullPath: '/library/journal?trip=A' }))
    specGlobals.navigateTo = vi.fn()
    journal.lastEnd.value = 'signed-out'
    status()
    expect(markSignedOut).not.toHaveBeenCalled()
    await wrapper.get(id('sign-in')).trigger('click')
    expect(markSignedOut).toHaveBeenCalledOnce()
    expect(specGlobals.navigateTo).toHaveBeenCalledWith('/login?redirect=%2Flibrary%2Fjournal%3Ftrip%3DA')
  })

  it('warns before anything is lost', async () => {
    journal.littleSpace.value = true
    expect(status().get(id('little-space')).text()).toContain('almost full')
    journal.kept.value = false
    await flushPromises()
    expect(wrapper.get(id('not-kept')).text()).toContain('keeps nothing')
    journal.owner.value = null
    await flushPromises()
    expect(wrapper.get(id('no-owner')).text()).toContain('once with a connection')
  })

  it('offers a photo that did not fit as a file, or once more', async () => {
    vi.useFakeTimers()
    const one = { id: 'u', photo: { picture: new ArrayBuffer(2), takenAt: '2026-10-12T16:30:00.000Z' } }
    journal.unsaved.value = [one]
    const names: string[] = []
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) { names.push(this.download) })
    const [file, again] = status().get(id('unsaved')).findAll('button')
    await file.trigger('click')
    expect(names).toEqual(['drink-2026-10-12.jpg'])
    await again.trigger('click')
    expect(journal.keepUnsaved).toHaveBeenCalledWith(one)
  })
})

describe('JournalTrip', () => {
  it('counts the trip up', async () => {
    const flavour = (key: string) => [{ key, strength: null }]
    wrapper = mount(JournalTrip, { global, props: { entries: [
      drink({ id: 'a', drink_name: 'Pils', brewery: 'Harbour', rating: 90, drink_again: 'yes', flavours: flavour('orange'), tasted_at: '2026-10-12T12:00:00Z' }),
      drink({ id: 'b', drink_name: 'Porter', drink_again: 'no', flavours: flavour('soapy'), tasted_at: '2026-10-14T12:00:00Z' }),
    ] } })
    expect(wrapper.get(id('trip-line')).text()).toMatch(/^2 drinks · 1 brewery · 12 Oct.* to 14 Oct 2026$/)
    const text = wrapper.text()
    for (const part of ['Your favourite', 'In the ones you liked', 'Orange', 'In the ones you did not like']) expect(text).toContain(part)
    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('open')).toEqual([['a']])
  })

  it('offers a recipe only with an AI and a drink that was liked', async () => {
    wrapper = mount(JournalTrip, { global, props: { entries: [drink({ rating: 90, tasted_at: '2026-10-12T12:00:00Z' })] } })
    expect(wrapper.find(id('trip-recipe')).exists()).toBe(false)
    await wrapper.setProps({ ai: true })
    await wrapper.get(id('trip-recipe')).trigger('click')
    expect(wrapper.emitted('recipe')).toHaveLength(1)
    await wrapper.setProps({ entries: [drink({ rating: 30, tasted_at: '2026-10-12T12:00:00Z' })] })
    expect(wrapper.find(id('trip-recipe')).exists()).toBe(false)
  })

  it('says how to get favourites when there are none', () => {
    wrapper = mount(JournalTrip, { global, props: { entries: [drink({ tasted_at: '2026-10-12T12:00:00Z' })] } })
    expect(wrapper.text()).toContain('your favourites are listed here')
    expect(wrapper.text()).not.toContain('Liked:')
  })
})

describe('JournalSheet', () => {
  async function sheet(entry: JournalEntry | null, props = {}) {
    vi.useFakeTimers()
    wrapper = mount(JournalSheet, { global, props: { open: true, entry, busy: null, dated: null, trips: ['Autumn'], places: ['Bar'], styles: ['Helles'], ...props } })
    await flushPromises()
    return wrapper
  }
  const wait = async () => {
    await vi.advanceTimersByTimeAsync(250)
    await flushPromises()
  }

  it('saves by itself what was changed, and nothing else', async () => {
    await sheet(drink({ drink_name: 'Pi', abv: 4.9, tasted_at: '2026-10-12T16:30:00.000Z' }))
    await wrapper.get(id('name')).setValue('Pils')
    await wrapper.get(id('again-yes')).trigger('click')
    expect(journal.save).not.toHaveBeenCalled()
    await wait()
    expect(journal.save.mock.calls).toEqual([['e', { drink_name: 'Pils', drink_again: 'yes' }]])
    await wait()
    expect(journal.save).toHaveBeenCalledOnce()
  })

  it('saves at once when the phone is put away', async () => {
    await sheet(drink({ drink_name: 'Pi' }))
    await wrapper.get(id('notes')).setValue('Half a sent')
    window.dispatchEvent(new Event('pagehide'))
    await flushPromises()
    expect(journal.save).toHaveBeenCalledWith('e', { notes: 'Half a sent' })
  })

  it('makes one drink from the first words, however fast they come', async () => {
    let made: (id: string) => void = () => {}
    journal.create.mockReturnValue(new Promise((resolve) => (made = resolve)))
    await sheet(null)
    expect(wrapper.find(id('next')).exists()).toBe(false)
    await wrapper.get(id('place')).setValue('Bar')
    await wait()
    expect(journal.create).not.toHaveBeenCalled()
    expect(wrapper.find(id('empty')).exists()).toBe(true)
    await wrapper.get(id('name')).setValue('Pils')
    await wait()
    await wrapper.get(id('name')).setValue('Pilsner')
    await wait()
    made('new-id')
    await flushPromises()
    expect(journal.create).toHaveBeenCalledOnce()
    expect(journal.create.mock.calls[0][0]).toMatchObject({ drink_name: 'Pils', place: 'Bar' })
    expect(journal.save.mock.calls).toEqual([['new-id', { drink_name: 'Pilsner' }]])
    expect(wrapper.emitted('created')).toEqual([['new-id']])
  })

  it('does not close on something the phone could not keep', async () => {
    journal.save.mockRejectedValueOnce(new DOMException('full', 'QuotaExceededError'))
    await sheet(drink({ drink_name: 'Pi' }))
    await wrapper.get(id('name')).setValue('Pils')
    await wrapper.get(id('done')).trigger('click')
    await flushPromises()
    expect(wrapper.emitted('close')).toBeUndefined()
    expect(wrapper.get(id('failure')).text()).toContain('could not keep it')
  })

  it('leaves a number that cannot be right where it is, and says so', async () => {
    await sheet(drink({ drink_name: 'Pils' }))
    await wrapper.get(id('rating')).setValue('200')
    await wait()
    expect(journal.save).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('A whole number from 1 to 100.')
  })

  it('offers names used before, with one tap', async () => {
    await sheet(drink({ drink_name: 'Pils' }))
    await wrapper.get(id('trip-used')).trigger('click')
    await wait()
    expect(journal.save).toHaveBeenCalledWith('e', { trip: 'Autumn' })
    expect(wrapper.find(id('trip-used')).exists()).toBe(false)
  })

  it('takes the place to the next drink as it stands in the box', async () => {
    await sheet(drink({ drink_name: 'Pils', trip: 'Autumn' }))
    await wrapper.get(id('place')).setValue(' New bar ')
    await wrapper.get(id('next')).trigger('click')
    expect(wrapper.emitted('next')).toEqual([[{ place: 'New bar', trip: 'Autumn' }]])
  })

  it('picks flavours in the same sheet, with how strong', async () => {
    await sheet(drink({ drink_name: 'Pils' }))
    await wrapper.get(id('pick')).trigger('click')
    wrapper.findComponent('[data-testid="picker"]' as any).vm.$emit('update:modelValue', [{ key: 'orange', strength: 2 }])
    await flushPromises()
    await wrapper.get('[data-testid="flavours-done"]').trigger('click')
    await wait()
    expect(journal.save).toHaveBeenCalledWith('e', { flavours: [{ key: 'orange', strength: 2 }] })
    expect(wrapper.get(id('flavours')).text()).toContain('Orange')
    await wrapper.get('[aria-label="Remove Orange"]').trigger('click')
    await wait()
    expect(journal.save).toHaveBeenLastCalledWith('e', { flavours: [] })
  })

  it('shows a photo large, says what it is of, and deletes it', async () => {
    journal.waitingPicture.mockResolvedValue(new ArrayBuffer(4))
    await sheet(drink({ drink_name: 'Pils', photos: [photo('here', { thumb: new ArrayBuffer(1), problem: 'Too large.' }), photo('there')] }))
    const [here, there] = wrapper.findAll(id('photo'))
    await there.trigger('click')
    await flushPromises()
    expect(wrapper.get(`${id('viewer')} img`).attributes('src')).toBe('http://localhost:8000/journal/photos/there/picture')
    await wrapper.get(`${id('viewer')} img`).trigger('error')
    expect(wrapper.text()).toContain('Look again when there is a connection')
    await wrapper.get(id('viewer-back')).trigger('click')
    await here.trigger('click')
    await flushPromises()
    expect(wrapper.get(`${id('viewer')} img`).attributes('src')).toBe('blob:x')
    expect(wrapper.text()).toContain('Too large.')
    await wrapper.get(id('kind-label')).trigger('click')
    expect(journal.setPhotoKind).toHaveBeenCalledWith('e', 'here', 'label')
    await wrapper.get(id('photo-delete')).trigger('click')
    await flushPromises()
    expect(journal.removePhoto).toHaveBeenCalledWith('e', 'here')
  })

  it('does not take the only thing a drink has', async () => {
    await sheet(drink({ photos: [photo('p')] }))
    await wrapper.get(id('photo')).trigger('click')
    expect(wrapper.find(id('photo-delete')).exists()).toBe(false)
    expect(wrapper.text()).toContain('This is all there is of this drink')
  })

  it('asks before it deletes a drink, and saves nothing of it after', async () => {
    await sheet(drink({ drink_name: 'Pils', photos: [photo('p')] }))
    await wrapper.get(id('name')).setValue('Pilsner')
    await wrapper.get(id('delete')).trigger('click')
    expect(wrapper.text()).toContain('Delete this drink and its photos?')
    await wrapper.get(id('delete-confirm')).trigger('click')
    await wait()
    expect(journal.remove).toHaveBeenCalledWith('e')
    expect(wrapper.emitted('close')).toHaveLength(1)
    wrapper.unmount()
    await flushPromises()
    expect(journal.save).not.toHaveBeenCalled()
    expect(journal.create).not.toHaveBeenCalled()
  })

  it('says why it was not uploaded, and which day the photo gave it', async () => {
    await sheet(drink({ drink_name: 'Pils', problem: 'Your journal is full.' }), { dated: '12 Oct 2026' })
    expect(wrapper.get(id('dated')).text()).toBe('Dated 12 Oct 2026, from the photo. You can change it below.')
    await wrapper.get(`${id('problem')} button`).trigger('click')
    expect(journal.retry).toHaveBeenCalledWith('e')
  })
})
