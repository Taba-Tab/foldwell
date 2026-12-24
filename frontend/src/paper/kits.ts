/** Which code of the plan is shown by which paper piece. The README explains how to add a new one. */

import type { InstancedBufferGeometry } from 'three'

import { Cut } from './cut'
import * as around from './pieces/around'
import * as furniture from './pieces/furniture'
import * as party from './pieces/party'
import * as tent from './pieces/tent'

type Draw = (cut: Cut) => void

const DRAWINGS: Record<string, Draw> = {
  'chair-resin': furniture.resinChair,
  'chair-chiavari': furniture.chiavariChair,
  'chair-folding': furniture.foldingChair,
  'stool-bar': furniture.barStool,
  'table-round-60': furniture.roundTable(2.5),
  'table-round-48': furniture.roundTable(2),
  'table-long-8': furniture.longTable(8),
  'table-long-6': furniture.longTable(6),
  'table-cocktail': furniture.highTable,
  'cloth-round-120': furniture.roundCloth,
  'cloth-long-8': furniture.longCloth,
  'cloth-cocktail': furniture.highCloth,
  runner: furniture.runner,
  'napkin-set': furniture.napkins,
  sofa: furniture.sofa,
  armchair: furniture.armchair,
  'table-coffee': furniture.coffeeTable,
  'wheelchair-place': furniture.wheelchairPlace,
  'dance-panel': party.dancePanel,
  'stage-deck': party.stageDeck,
  'stage-steps': party.stageSteps,
  'stage-backdrop': party.backdrop,
  'access-ramp': party.accessRamp,
  'light-post': party.lightPost,
  uplight: party.uplight,
  'power-box': party.powerBox,
  generator: party.generator,
  'bar-counter': party.barCounter,
  'buffet-counter': party.buffetCounter,
  'chafing-dish': party.chafingDish,
  'drink-tub': party.drinkTub,
  heater: party.heater,
  umbrella: party.umbrella,
  fan: party.fan,
  'shade-sail': party.shadeSail,
  'side-wall': party.sideWall,
  'dj-gear': party.djGear,
  'lantern-set': party.lantern,
  // Not on the list of rental items
  bulb: party.bulb,
  flag: tent.flag,
  stake: tent.stake,
  weight: tent.weight,
  'pole-20': tent.pole(tent.heights(20)[0]),
  'pole-30': tent.pole(tent.heights(30)[0]),
  'pole-40': tent.pole(tent.heights(40)[0]),
  trees: (cut) => { around.cypress(cut); around.roundTree(cut); around.palm(cut) },
  people: around.people,
  truck: around.truck,
}

/** Items that the owner has added without a paper model are shown as a plain box with their real size. */
const plainBox = ([w, d, h]: [number, number, number]): Draw => (cut) => { cut.box(w, h, d) }

export const hasModel = (code: string) => code in DRAWINGS || code.startsWith('tent-')

export function geometryOf(code: string, size: [number, number, number] = [2, 2, 2]): InstancedBufferGeometry {
  if (code.startsWith('tent-')) return tent.roof(code.slice(5))
  const cut = new Cut()
  ;(DRAWINGS[code] ?? plainBox(size))(cut)
  return cut.geometry()
}

export const MODEL_CODES = Object.keys(DRAWINGS)
