/** Where Fast urPal's island goes when it's in the way of something urPal clicks. Everything in CSS pixels. */
export type Place = [x: number, y: number]
type Size = { width: number; height: number }

const TOP = 8      // the island's own distance from the top of the screen
const EDGE = 16    // and from the sides, once it has moved there
const HALF = 200   // half of the widest it gets (the koi pond)
const ROOM = 36    // free room between it and the spot
const LOWER = .42  // the second row, as a part of the screen's height

/** All its places, as moves from the middle of the top, where it's at home. */
export function places(screen: Size): Place[] {
  const side = Math.round(screen.width / 2 - HALF - EDGE), low = Math.round(screen.height * LOWER)
  return side > HALF / 2 ? [[0, 0], [-side, 0], [side, 0], [-side, low], [side, low]] : [[0, 0], [0, low]]
}

/** The nearest place that doesn't cover the newest spot, and as few of the ones before it as can be. Null: stay. */
export function freePlace(island: Size, screen: Size, spots: Place[], at: Place): Place | null {
  const covers = (place: Place, [x, y]: Place) =>
    Math.abs(x - screen.width / 2 - place[0]) < island.width / 2 + ROOM && y > TOP + place[1] - ROOM && y < TOP + place[1] + island.height + ROOM
  const newest = spots[0]
  if (!newest || !covers(at, newest)) return null
  const cost = (place: Place) => spots.slice(1).filter(spot => covers(place, spot)).length * 1e5 + Math.hypot(place[0] - at[0], place[1] - at[1])
  return places(screen).filter(place => !covers(place, newest)).sort((a, b) => cost(a) - cost(b))[0] ?? null
}
