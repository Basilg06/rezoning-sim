/* District rules, copied from the NYC Zoning Resolution as read on 22 Dec 2026.
   far: [standard, with affordable homes]. base / max: heights in feet, same order.
   front: required front yard. tower: may rise past max on a smaller footprint.
   sep: sky exposure plane, [height where it starts, slope on a narrow street, slope on a wide street].
   Sources: 23-21, 23-22 (floor area), 23-321 (front yards), 23-342 (rear yards), 23-362 (coverage), 23-422, 23-432, 23-435 (height),
   33-122, 33-432 (commercial), 43-12, 43-132, 43-262, 43-43, 43-45, 43-46 (manufacturing), 34-112 (which R rules a C district uses). */
const R = {
  R4:   { far: [1, 1], base: [35, 35], max: [35, 35], front: 10 },
  R5:   { far: [1.5, 1.5], base: [35, 35], max: [45, 45], front: 10 },
  R5D:  { far: [2, 2], base: [45, 45], max: [45, 45], front: 5 },
  R6B:  { far: [2, 2.4], base: [45, 45], max: [55, 65] },
  R6A:  { far: [3, 3.9], base: [65, 65], max: [75, 95] },
  R7A:  { far: [4, 5.01], base: [75, 85], max: [85, 115] },
  R7X:  { far: [5, 6], base: [95, 105], max: [125, 145] },
  R8A:  { far: [6.02, 7.2], base: [95, 105], max: [125, 145] },
  R9A:  { far: [7.52, 9.02], base: [105, 135], max: [145, 185], baseN: [95, 135], maxN: [135, 185] },
  R10A: { far: [10, 12], base: [155, 155], max: [215, 235], baseN: [125, 155], maxN: [185, 235] },
  R10:  { far: [10, 12], base: [155, 155], max: [215, 235], baseN: [125, 155], maxN: [185, 235], tower: 1 },
  R12:  { far: [15, 18], base: [155, 155], max: [325, 395], tower: 1 },
};
const homes = k => ({ ...R[k], kind: "homes" });
const office = (far, o) => ({ far: [far, far], kind: "offices", ...o });
const loft = (far, o) => ({ far: [far, far], kind: "workspace", ...o });
const fix = (b, m) => ({ base: [b, b], max: [m, m] });
const S60 = { sep: [60, 2.7, 5.6] }, S85 = { sep: [85, 2.7, 5.6] };
const ZONES = [
  { g: "Homes", z: "R4", t: "Low houses", uses: [homes("R4")] },
  { g: "Homes", z: "R5", t: "Rowhouses", uses: [homes("R5")] },
  { g: "Homes", z: "R5D", t: "4 stories", uses: [homes("R5D")] },
  { g: "Homes", z: "R6B", t: "Brownstone scale", uses: [homes("R6B")] },
  { g: "Homes", z: "R6A", t: "Midrise", uses: [homes("R6A")] },
  { g: "Homes", z: "R7A", t: "Midrise", uses: [homes("R7A")] },
  { g: "Homes", z: "R7X", t: "Taller midrise", uses: [homes("R7X")] },
  { g: "Homes", z: "R8A", t: "Big apartment block", uses: [homes("R8A")] },
  { g: "Homes", z: "R9A", t: "High-rise, capped", uses: [homes("R9A")] },
  { g: "Homes", z: "R10A", t: "High-rise, capped", uses: [homes("R10A")] },
  { g: "Homes", z: "R10", t: "Tower", uses: [homes("R10")] },
  { g: "Homes", z: "R12", t: "Tallest homes", uses: [homes("R12")] },
  { g: "Commercial", z: "C4-5X", t: "Shops, homes, offices", uses: [homes("R7X"), office(4, fix(95, 125))] },
  { g: "Commercial", z: "C6-2A", t: "Midrise downtown", uses: [homes("R8A"), office(6, fix(95, 125))] },
  { g: "Commercial", z: "C6-4", t: "Downtown tower", uses: [office(10, { ...S85, tower: 2 }), homes("R10")] },
  { g: "Commercial", z: "C5-3", t: "Midtown scale", uses: [office(15, { ...S85, tower: 2 }), homes("R10")] },
  { g: "Workspace", z: "M1-1", t: "One or two floors", uses: [loft(1, { sep: [30, 1, 1] })] },
  { g: "Workspace", z: "M1-4", t: "Low industrial", uses: [loft(2, { ...S60, tower: 2 })] },
  { g: "Workspace", z: "M1-5", t: "Loft", uses: [loft(5, { ...S85, tower: 2 })] },
  { g: "Workspace", z: "M1-2A", t: "Low loft", uses: [loft(3, fix(65, 95))] },
  { g: "Workspace", z: "M1-4A", t: "Midrise loft", uses: [loft(5, fix(125, 155))] },
  { g: "Workspace", z: "M1-6A", t: "Loft tower", uses: [loft(8, fix(155, 245))] },
];
if (typeof module !== "undefined") module.exports = { ZONES };
