/** What the crew has to know about a place, and when it comes. The customer answers in the booking, and the office can correct it. */

import { type Place, minuteText } from '@/api/orders'
import { longDay } from '@/api/plans'

import { Area, type Errors, Input, Select, read } from './Fields'

const HOURS = Array.from({ length: 13 }, (_, i) => [String(i + 6), minuteText((i + 6) * 60)] as const)
const PARTS = [['morning', 'In the morning, 8 am to 12'], ['afternoon', 'In the afternoon, 12 to 5 pm']] as const
export const GROUNDS = [['grass', 'Grass'], ['gravel', 'Gravel'], ['asphalt', 'Asphalt'], ['concrete', 'Concrete']] as const

interface Props { place: Place; errors: Errors }

export function WhenFields({ place, errors, options, delivery, pickup }: Props & { options: Record<string, boolean>; delivery: string; pickup: string }) {
  return (
    <div className="two-fields">
      {options.exact_window
        ? <Select label={`Delivery on ${longDay(delivery)}`} name="exact_hour" errors={errors} options={HOURS} defaultValue={String(place.exact_hour ?? 9)} help="At this hour, give or take half an hour." />
        : <Select label={`Delivery on ${longDay(delivery)}`} name="delivery_part" errors={errors} options={PARTS} defaultValue={place.delivery_part ?? 'morning'} />}
      {options.late_pickup
        ? <p className="field"><span>Pickup on {longDay(pickup)}</span>After 10 pm, when the last guest has left.</p>
        : <Select label={`Pickup on ${longDay(pickup)}`} name="pickup_part" errors={errors} options={PARTS} defaultValue={place.pickup_part ?? 'morning'} />}
    </div>
  )
}

export function CrewFields({ place, errors }: Props) {
  return (
    <>
      <div className="two-fields">
        <Input label="A narrow gate or door?" name="gate" errors={errors} maxLength={200} defaultValue={place.gate} placeholder="Garden gate, 36 inches" />
        <Input label="Steps on the way?" name="steps" errors={errors} maxLength={200} defaultValue={place.steps} placeholder="Three steps down to the lawn" />
        <Input label="A slope, or wet ground?" name="slope" errors={errors} maxLength={200} defaultValue={place.slope} />
        <Input label="Where is power?" name="power" errors={errors} maxLength={200} defaultValue={place.power} placeholder="Outlet at the kitchen door" />
      </div>
      <Input label="Where can the truck stop?" name="parking" errors={errors} maxLength={200} defaultValue={place.parking} />
      <Area label="Anything else?" name="note" errors={errors} maxLength={600} defaultValue={place.note} placeholder="A dog that likes chair legs, sprinklers at 6 am" />
    </>
  )
}

/** Fields that are not in the form (a late pickup has no choice) are left out, so the server keeps its own answer. */
export function placeOf(values: FormData): Place {
  const texts = Object.fromEntries(['gate', 'steps', 'slope', 'power', 'parking', 'note'].map((name) => [name, read(values, name)]))
  const parts = Object.fromEntries(['delivery_part', 'pickup_part'].filter((name) => values.has(name)).map((name) => [name, read(values, name)]))
  return { ...texts, ...parts, ...(values.has('exact_hour') && { exact_hour: Number(read(values, 'exact_hour')) }) }
}
