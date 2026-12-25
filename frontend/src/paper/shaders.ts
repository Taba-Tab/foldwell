/** The shaders of the paper model. One look for all pieces: flat panels, fold lines, grain, one sun, the sky and paper lamps. */

export const LAMPS = 14

/** Standing up from the sheet. Used for the picture and for the shadows, so that both always fit together. */
const FOLD = /* glsl */ `
in vec3 position;
in vec4 aQuad;
in float aTone;
in vec4 iPlace;   // x, z, turn, height above the ground
in vec4 iState;   // fold 0..1, seed 0..1, stretch along x, variant
in vec3 iTint;    // palette places of skin, clothes and hair, or a turned panel in x

uniform mat4 projectionMatrix, viewMatrix;
uniform vec3 cameraPosition;

out vec3 vPlace;
out vec4 vQuad;
out vec3 vTint;
flat out float vTone;
flat out vec2 vSelf;   // seed, how much of the blue of the sheet is still in the paper

float soft(float t) { t = clamp(t, 0., 1.); return t * t * (3. - 2. * t); }
/** Paper has a little spring: it goes slightly too far and comes back. */
float spring(float t) { t = clamp(t, 0., 1.); float s = t - 1.; return 1. + s * s * (2.1 * s + 1.1); }
vec3 around(vec3 p, vec3 axis, float a) { return p * cos(a) + cross(axis, p) * sin(a) + axis * dot(axis, p) * (1. - cos(a)); }
vec2 turned(vec2 p, float a) { float c = cos(a), s = sin(a); return vec2(p.x * c - p.y * s, p.x * s + p.y * c); }
`

export const PIECE_VERTEX = /* glsl */ `${FOLD}
in vec4 aFlapAt;  // a point on the fold, and the direction of the fold on the ground
in vec4 aFlapBy;  // angle while folded, start, lean, variant

void main() {
  float fold = iState.x, seed = iState.y;
  vec3 p = position;
  bool mine = fold > 0.001 && (iState.w == aFlapBy.w || aFlapBy.w == 0.);
  if (iState.z > 0.) p.x *= iState.z;
  float up = spring(fold / .8);
  if (aFlapBy.x != 0.) {
    float open = aFlapBy.y > 0. ? spring((fold - aFlapBy.y) / (1. - aFlapBy.y)) : up;
    vec3 axis = vec3(cos(aFlapAt.w), 0., sin(aFlapAt.w));
    p = aFlapAt.xyz + around(p - aFlapAt.xyz, axis, aFlapBy.x * (1. - open));
  }
  float a = up * 1.5708;
  // Nothing made of paper stands perfectly straight.
  float crooked = (seed - .5) * .035 * aFlapBy.z;
  p = vec3(p.x + crooked * p.y, p.y * sin(a) + .02, p.z - aFlapBy.z * p.y * cos(a));
  p.xz = turned(p.xz, iPlace.z) + iPlace.xy;
  p.y += iPlace.w * min(1., fold * 1.4);
  vPlace = p;
  vQuad = aQuad;
  vTone = aTone;
  vTint = iTint;
  vSelf = vec2(seed, 1. - soft(fold / .22));
  gl_Position = mine ? projectionMatrix * viewMatrix * vec4(p, 1.) : vec4(2., 2., 2., 1.);
}`

/**
 * The tent. Its roof is one long pleated sheet that runs around the tent, pulled open like an accordion.
 * position.x: way along the edge, from the middle of the right side to the middle of the left side. position.y: from the
 * edge (0) to the ridge (1), below 0 the hanging edge. position.z: -1 or 1 for the back or front half.
 */
export const TENT_VERTEX = /* glsl */ `${FOLD}
in vec4 aRoof;    // 1 for the crest of a pleat and -1 for its valley, length of the hanging edge, side of the paper, kind of part
in vec4 iTent;    // width, length, height of the edge, height of the ridge

out float vInside;
out float vWay;

const float FACET = 2.5, PLEAT = .62, PRESSED = .085;

/** The place on the edge of the tent after a way, and the place on the ridge above it. */
void edge(float way, out vec2 low, out vec2 high) {
  float w = iTent.x * .5, l = iTent.y * .5, ridge = l - w;
  if (way < w) { low = vec2(-l, way); high = vec2(-ridge, 0.); }
  else if (way < w + 2. * l) { float x = way - w - l; low = vec2(x, w); high = vec2(x * ridge / l, 0.); }
  else { low = vec2(l, w - (way - w - 2. * l)); high = vec2(ridge, 0.); }
}

void main() {
  float opened = iState.x, whole = iTent.x + iTent.y;
  float lead = opened * (whole + 6.) - 6. * (1. - opened);
  float way = position.x, t = position.y;
  // Behind the front of the movement the pleats are pressed together. The change takes about two stripes.
  float over = max(0., way - lead), pressed = 1. - exp(-over / 3.5);
  float now = way - over + (1. - exp(-over / 3.5)) * 1.7 + over * PRESSED;
  now = min(now, whole);
  float wide = FACET * mix(1., PRESSED, pressed);
  float deep = mix(PLEAT, .5 * sqrt(max(.01, FACET * FACET + PLEAT * PLEAT * 4. - wide * wide)), pressed);
  vec2 low, high;
  edge(now, low, high);
  float raise = max(0., t);
  // The cloth hangs through a little between edge and ridge.
  float height = mix(iTent.z, iTent.w, .56 * raise + .44 * raise * raise);
  vec2 flat_ = mix(low, high, raise);
  vec2 away = normalize(low - high + vec2(1e-4));
  float crest = aRoof.x * deep * mix(1., .42, raise);
  height += crest * mix(.35, .9, raise);
  flat_ += away * crest * mix(.75, .1, raise);
  if (t < 0.) height += t * aRoof.y;
  // The second side of the paper
  height -= aRoof.z * .14;
  flat_ -= away * aRoof.z * .1;
  // The paper comes from the right side, so the open half looks at the visitor.
  vec3 p = vec3(-flat_.x, height, flat_.y * position.z);
  bool gone = opened <= .001 || lead < -3.;
  p.xz = turned(p.xz, iPlace.z) + iPlace.xy;
  vPlace = p;
  vQuad = aQuad;
  vTone = aTone;
  vTint = iTint;
  vSelf = vec2(iState.y, 0.);
  vInside = aRoof.z;
  vWay = raise;
  gl_Position = gone ? vec4(2., 2., 2., 1.) : projectionMatrix * viewMatrix * vec4(p, 1.);
}`

const LIGHT = /* glsl */ `
precision highp float;
precision highp sampler2DShadow;
uniform int uPass;             // 0: picture for the screen, 2: one of many pictures that are added up
uniform bool uEvening;
uniform vec3 uSheet;           // the blue of the page
uniform sampler2DShadow uShadowA, uShadowB;
uniform mat4 uToA, uToB;
uniform vec3 uDirA, uColorA;   // sun, or the light of the evening sky
uniform vec3 uDirB, uColorB;   // the sky, seen from straight above while things move and from all sides when they rest
uniform vec3 uRest;            // light that has no direction any more
uniform vec3 uBounce;          // blue light that comes back from the sheet
uniform vec4 uLamps[${LAMPS}]; // place and strength of paper lanterns and light strings
uniform vec3 uLampColor;
uniform int uLampCount;
uniform vec4 uLampNow;         // the one lamp that throws shadows in this picture
uniform float uTexel;          // size of one point of the shadow map

out vec4 color;

float shade(sampler2DShadow map, mat4 to, vec3 place, float wide) {
  vec4 q = to * vec4(place, 1.);
  vec3 s = q.xyz / q.w * .5 + .5;
  if (q.w <= 0. || any(greaterThan(abs(s - .5), vec3(.5)))) return 1.;
  float sum = 0.;
  if (wide <= 1.) {
    vec2 e = vec2(uTexel) * .75;
    sum = textureLod(map, vec3(s.xy + e * vec2(-1., -.4), s.z), 0.) + textureLod(map, vec3(s.xy + e * vec2(.4, -1.), s.z), 0.)
        + textureLod(map, vec3(s.xy + e * vec2(1., .4), s.z), 0.) + textureLod(map, vec3(s.xy + e * vec2(-.4, 1.), s.z), 0.);
    return sum * .25;
  }
  // A wide, soft edge: twelve places on a spiral
  for (int i = 0; i < 12; i++) {
    float r = sqrt((float(i) + .5) / 12.) * wide * uTexel, a = float(i) * 2.39996;
    sum += textureLod(map, vec3(s.xy + vec2(cos(a), sin(a)) * r, s.z), 0.);
  }
  return sum / 12.;
}

/** Bright places are bent back gently, so that white paper never burns out. */
vec3 gentle(vec3 c) { vec3 over = max(vec3(0.), c - .72); return min(c, vec3(.72)) + .28 * (1. - exp(-over / .28)); }
vec3 encode(vec3 c) { return mix(1.055 * pow(max(c, vec3(0.)), vec3(1. / 2.4)) - .055, c * 12.92, vec3(lessThan(c, vec3(.0031308)))); }
vec4 finish(vec3 c) { return vec4(uPass == 2 ? c : encode(gentle(c)), 1.); }

float falloff(float d) { return 1. / (1. + d * d * .011); }

/** Warm light of all lamps on a surface. While things move, it has no shadows. */
vec3 lamps(vec3 place, vec3 normal, float wrap) {
  vec3 sum = vec3(0.);
  if (uPass == 2) {
    vec3 to = uLampNow.xyz - place;
    float d = length(to), hit = max(0., (dot(normal, to / d) + wrap) / (1. + wrap));
    if (hit > 0. && uLampNow.w > 0.) sum = uLampColor * uLampNow.w * float(uLampCount) * hit * falloff(d) * shade(uShadowB, uToB, place + normal * .2, 3.);
    return sum;
  }
  for (int i = 0; i < uLampCount; i++) {
    vec3 to = uLamps[i].xyz - place;
    float d = length(to);
    sum += uLampColor * uLamps[i].w * max(0., (dot(normal, to / d) + wrap) / (1. + wrap)) * falloff(d) * .8;
  }
  return sum;
}
`

/** For the shadow maps: only the depth counts. This shader must not read the maps that are being drawn. */
export const DEPTH_FRAGMENT = /* glsl */ `
precision highp float;
out vec4 color;
void main() { color = vec4(1.); }`

export const PAPER_FRAGMENT = /* glsl */ `${LIGHT}
in vec3 vPlace;
in vec4 vQuad;
in vec3 vTint;
flat in float vTone;
flat in vec2 vSelf;
#ifdef TENT
in float vInside;
in float vWay;
#endif
uniform vec3 uTones[16];
uniform vec3 uPeople[14];
uniform sampler2D uGrain;
uniform vec3 cameraPosition;
uniform float uGlow;           // how much light goes through the paper of the roof

vec3 toneOf(int slot) {
  if (slot == 8) return uPeople[int(vTint.x + .5)];
  if (slot == 9) return uPeople[int(vTint.y + .5)];
  if (slot == 10) return uPeople[int(vTint.z + .5)];
  if (slot == 15) return vTint.x > .5 ? uTones[1] : uTones[0];
  return uTones[slot];
}

void main() {
  int slot = int(vTone + .5);
  vec3 toEye = normalize(cameraPosition - vPlace);
  vec3 normal = normalize(cross(dFdx(vPlace), dFdy(vPlace)));
  if (dot(normal, toEye) < 0.) normal = -normal;

  vec3 paper = toneOf(slot);
  // Fibers, and a panel that is a tiny bit brighter or darker than its neighbor
  vec3 across = abs(normal);
  vec2 lie = across.y > .6 ? vPlace.xz : across.x > across.z ? vPlace.zy : vPlace.xy;
  float fiber = texture(uGrain, lie * .16 + vSelf.x).r - .5, cloud = texture(uGrain, lie * .017 + vSelf.x * 3.).r - .5;
  paper *= 1. + fiber * .085 + cloud * .05;

  // The light catches on folds and cut edges.
  if (vQuad.z > 0.) {
    vec2 away = min(vQuad.xy, vQuad.zw - vQuad.xy);
    float d = min(away.x, away.y), px = fwidth(d);
    float crease = (1. - smoothstep(.035, .035 + max(px * 1.2, .02), d)) * clamp(.10 / max(px, .02), 0., 1.);
    paper = mix(paper, paper * 1.1 + .05, crease * .55);
    paper *= 1. - .07 * (1. - smoothstep(.08, .32, d)) * clamp(.3 / max(px, .02), 0., 1.);
  }

  vec3 place = vPlace + normal * .16;
  float sun = max(0., dot(normal, uDirA)), open = shade(uShadowA, uToA, place, uPass == 2 ? 1. : 2.2);
#ifdef TENT
  // A glowing roof takes little color from the moon, so its white stripes stay cream.
  if (uEvening) sun *= .45;
#endif
  vec3 light = uRest + uBounce * (.5 - .5 * normal.y) + uColorA * sun * open;
  if (uPass == 2 && !uEvening) light += uColorB * max(0., dot(normal, uDirB)) / max(.16, uDirB.y) * shade(uShadowB, uToB, place, 1.);
  else if (uPass == 0) {
    float above = shade(uShadowB, uToB, place + vec3(0., .35, 0.), uEvening ? 3. : 9.);
    light += uColorB * (.5 + .5 * normal.y) * mix(.36, 1., above);
  }
  if (uLampCount > 0) light += lamps(vPlace, normal, .15);
  vec3 seen = paper * light;

#ifdef TENT
  // Sun or lantern light comes through the thin paper of the roof.
  vec3 through = uEvening ? lamps(vPlace, -normal, .55) * (uPass == 2 ? 0. : 1.) : vec3(0.);
  if (uEvening) {
    vec3 sum = vec3(0.);
    for (int i = 0; i < uLampCount; i++) {
      vec3 to = uLamps[i].xyz - vPlace;
      float d = length(to);
      sum += uLampColor * uLamps[i].w * (.35 + .65 * max(0., dot(-normal, to / d))) * falloff(d * 1.08);
    }
    through = sum;
    // Two layers of paper lie on each other along the folds, so less light comes through there.
    vec2 rim = min(vQuad.xy, vQuad.zw - vQuad.xy);
    through *= 1. - .22 * (1. - smoothstep(.05, .4, rim.x));
  }
  seen += paper * paper * through * uGlow;
  if (!uEvening && vInside > .5) seen += paper * uColorA * .22;
#endif
  if (slot == 11) seen = mix(seen, paper * (uEvening ? 1.25 : .96), uEvening ? 1. : .4);
  if (slot == 12) seen = paper * (uEvening ? 1.5 : 1.);
  // At the start of the movement the paper is still a part of the blue sheet.
  seen = mix(seen, uSheet, vSelf.y);
  color = finish(seen);
}`

/** The sheet itself. Without a shadow it has exactly the blue of the page. */
export const GROUND_VERTEX = /* glsl */ `
in vec3 position;
uniform mat4 projectionMatrix, viewMatrix;
out vec3 vPlace;
void main() { vPlace = position; gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.); }`

const GROUND_LIGHT = /* glsl */ `
uniform vec3 uShadowTint;      // what the darkest shadow makes of the sheet
/** How much of the light arrives at a place of the sheet. 1 means that nothing is in the way. */
float daylight(vec3 place) {
  float sun = shade(uShadowA, uToA, place + vec3(0., .05, 0.), uPass == 2 ? 1. : 2.4);
  float sky = shade(uShadowB, uToB, place + vec3(0., .05, 0.), uPass == 2 ? 1. : 11.);
  if (uEvening) return uPass == 2 ? sun : mix(.55, 1., sun) * mix(.7, 1., shade(uShadowB, uToB, place, 8.));
  return uPass == 2 ? sun * .66 + sky * .34 : sun * .66 + mix(.45, 1., sky) * .34;
}
vec3 onSheet(vec3 ink, vec3 place) {
  vec3 seen = ink * mix(uShadowTint, vec3(1.), daylight(place));
  if (uLampCount > 0) seen += (ink * .8 + vec3(.1, .062, .05)) * lamps(place, vec3(0., 1., 0.), 0.) * .8;
  return seen;
}
`

export const GROUND_FRAGMENT = /* glsl */ `${LIGHT}${GROUND_LIGHT}
in vec3 vPlace;
uniform vec3 uLine;
uniform vec2 uGrid;            // strength of the fine and of the strong lines
uniform float uSquare;         // feet between two fine lines
uniform vec4 uEdge;            // soft border above and below, height of the picture, soft border at the sides, width, in pixels
float lines(vec2 p, float every, float wide) {
  vec2 q = abs(fract(p / every - .5) - .5) * every, px = fwidth(p);
  vec2 hit = (1. - smoothstep(vec2(wide * .5), vec2(wide * .5) + px, q)) * min(vec2(1.), vec2(wide) / px);
  return max(hit.x, hit.y);
}
void main() {
  float ink = max(lines(vPlace.xz, uSquare, uSquare * .018) * uGrid.x, lines(vPlace.xz, uSquare * 2., uSquare * .032) * uGrid.y);
  if (uEdge.x > 0.) ink *= smoothstep(0., uEdge.x, min(gl_FragCoord.y, uEdge.y - gl_FragCoord.y));
  if (uEdge.z > 0.) ink *= smoothstep(0., uEdge.z, min(gl_FragCoord.x, uEdge.w - gl_FragCoord.x));
  color = finish(onSheet(mix(uSheet, uLine, ink), vPlace));
}`

/** White lines: flat on the sheet, or in the air for the part of a tent that is still a drawing. */
export const LINE_VERTEX = /* glsl */ `
in vec3 position;              // x: along the line, y: across, -0.5..0.5
in vec3 iFrom, iTo;
in vec4 iLook;                 // width in feet, strength, length of a dash, time it takes to draw it
in vec4 iWhen;                 // moments: drawn, piece stands on it, fades away; and what is left of it below the piece
uniform mat4 projectionMatrix, viewMatrix;
uniform vec3 cameraPosition;
uniform float uTime, uScale;   // seconds, feet per pixel
out vec3 vPlace;
out vec3 vLine;                // way along the line, dash, strength
out float vAcross;
void main() {
  float there = clamp((uTime - iWhen.x) / max(iLook.w, .001), 0., 1.);
  float strength = iLook.y * mix(1., iWhen.w, smoothstep(iWhen.y, iWhen.y + .5, uTime)) * (1. - smoothstep(iWhen.z, iWhen.z + .7, uTime));
  vec3 way = (iTo - iFrom) * there, middle = iFrom + way * (position.x + .5);
  float size = length(way);
  bool flat_ = iFrom.y + iTo.y < .2;
  vec3 facing = flat_ ? vec3(0., 1., 0.) : normalize(cameraPosition - middle);
  vec3 side = normalize(cross(way + vec3(1e-5, 0., 0.), facing));
  // Never thinner than about one pixel, only weaker
  float wide = max(iLook.x, uScale * 1.1);
  vPlace = middle + side * position.y * (wide + uScale) + normalize(way + vec3(1e-5)) * position.x * wide * .9;
  vPlace.y += flat_ ? .03 : 0.;
  vLine = vec3((position.x + .5) * size, iLook.z, strength * min(1., iLook.x / wide));
  vAcross = position.y * (wide + uScale) / wide;
  gl_Position = there <= 0. || strength <= 0. ? vec4(2., 2., 2., 1.) : projectionMatrix * viewMatrix * vec4(vPlace, 1.);
}`

export const LINE_FRAGMENT = /* glsl */ `${LIGHT}${GROUND_LIGHT}
in vec3 vPlace;
in vec3 vLine;
in float vAcross;
uniform vec3 uLine;
void main() {
  float px = fwidth(vAcross), body = 1. - smoothstep(.5 - px, .5, abs(vAcross));
  if (vLine.y > 0. && fract(vLine.x / vLine.y) > .58) discard;
  vec3 ink = vPlace.y > .2 ? uLine : onSheet(uLine, vPlace);
  color = vec4(uPass == 2 ? ink : encode(gentle(ink)), body * vLine.z);
}`

/** Words: sizes on the sheet and the name on the truck. */
export const WORD_VERTEX = /* glsl */ `
in vec3 position;
in vec3 iMiddle, iRight, iUp;
in vec4 iCut;                  // place of the word in the picture with all words
in vec2 iInk;                  // strength, 0 line color or 1 ink
uniform mat4 projectionMatrix, viewMatrix;
out vec3 vPlace;
out vec2 vCut;
flat out vec2 vInk;
void main() {
  vPlace = iMiddle + iRight * position.x + iUp * position.y;
  vCut = iCut.xy + iCut.zw * (position.xy + .5);
  vInk = iInk;
  gl_Position = projectionMatrix * viewMatrix * vec4(vPlace, 1.);
}`

export const WORD_FRAGMENT = /* glsl */ `${LIGHT}${GROUND_LIGHT}
in vec3 vPlace;
in vec2 vCut;
flat in vec2 vInk;
uniform vec3 uLine, uInk;
uniform sampler2D uWords;
void main() {
  float cover = texture(uWords, vCut).a * vInk.x;
  if (cover < .01) discard;
  vec3 ink = vInk.y > .5 ? uInk : onSheet(uLine, vPlace);
  color = vec4(uPass == 2 ? ink : encode(gentle(ink)), cover);
}`

/** A warm glow around every bulb in the evening. */
export const HALO_VERTEX = /* glsl */ `
in vec3 position;
in vec4 iBulb;                 // place and size
uniform mat4 projectionMatrix, viewMatrix;
out vec2 vAt;
void main() {
  vec4 p = viewMatrix * vec4(iBulb.xyz, 1.);
  p.xy += position.xy * iBulb.w;
  p.z += .6;
  vAt = position.xy * 2.;
  gl_Position = projectionMatrix * p;
}`

export const HALO_FRAGMENT = /* glsl */ `
precision highp float;
uniform vec3 uLampColor;
uniform float uHalo;
in vec2 vAt;
out vec4 color;
void main() {
  float d = length(vAt), light = pow(max(0., 1. - d), 2.4) * uHalo;
  color = vec4(uLampColor * light, 0.);
}`

/** Puts the added pictures on the screen. */
export const SCREEN_VERTEX = /* glsl */ `
in vec3 position;
out vec2 vAt;
void main() { vAt = position.xy + .5; gl_Position = vec4(position.xy * 2., 0., 1.); }`

export const SCREEN_FRAGMENT = /* glsl */ `
precision highp float;
uniform sampler2D uPicture;
uniform float uWeight;         // above 0: copy one picture into the sum. Below 0: show the sum, -1 completely
in vec2 vAt;
out vec4 color;
vec3 gentle(vec3 c) { vec3 over = max(vec3(0.), c - .72); return min(c, vec3(.72)) + .28 * (1. - exp(-over / .28)); }
vec3 encode(vec3 c) { return mix(1.055 * pow(max(c, vec3(0.)), vec3(1. / 2.4)) - .055, c * 12.92, vec3(lessThan(c, vec3(.0031308)))); }
void main() {
  vec3 c = texture(uPicture, vAt).rgb;
  color = uWeight > 0. ? vec4(c, uWeight) : vec4(encode(gentle(c)), -uWeight);
}`
