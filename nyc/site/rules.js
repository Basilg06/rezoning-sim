/* District rules, copied from the NYC Zoning Resolution as read on 23 Dec 2026.
   far: [standard, with affordable homes]. base / max: heights in feet, same order. A name ending in N is the number for a lot that isn't on a wide street, where it differs.
   front: required front yard. tower: may rise past max on a smaller footprint.
   sep: sky exposure plane, [height where it starts, slope on a narrow street, slope on a wide street].
   house: one- or two-family houses, "detached", "semi" (sharing one wall) or "row"; side: side yard; lot: smallest lot [sq ft, ft wide]; cov: most of the lot a house may cover; fam: homes in each.
   Sources: 23-11 (lot sizes), 23-21, 23-22 (floor area), 23-321 (front yards), 23-332, 23-334 (side yards), 23-342 (rear yards), 23-361, 23-362 (coverage), 23-421, 23-422, 23-424, 23-432, 23-435 (height),
   33-122, 33-431, 33-432, 33-451 (commercial), 43-12, 43-132, 43-133, 43-262, 43-43, 43-45, 43-46 (manufacturing), 34-112 (which R rules a C district uses), 123-64 (paired M1 and R districts). */
const R = {
  R6:   { far: [3, 3.9], farN: [2.2, 3.9], base: [65, 65], max: [75, 95], baseN: [45, 65], maxN: [55, 85] },
  "R6-1": { far: [3, 3.9], base: [65, 65], max: [75, 95] },
  R6B:  { far: [2, 2.4], base: [45, 45], max: [55, 65] },
  R6A:  { far: [3, 3.9], base: [65, 65], max: [75, 95] },
  R6D:  { far: [2.5, 3], base: [45, 55], max: [65, 75] },
  R7:   { far: [4, 5.01], farN: [3.44, 5.01], base: [75, 85], max: [85, 115], baseN: [65, 85], maxN: [75, 105] },
  R7A:  { far: [4, 5.01], base: [75, 85], max: [85, 115] },
  R7B:  { far: [3, 3.9], base: [65, 65], max: [75, 95] },
  R7D:  { far: [4.66, 5.6], base: [85, 95], max: [105, 125] },
  R7X:  { far: [5, 6], base: [95, 105], max: [125, 145] },
  R8:   { far: [7.2, 8.64], farN: [6.02, 7.2], base: [95, 125], max: [135, 175], baseN: [85, 105], maxN: [115, 145] },
  R8A:  { far: [6.02, 7.2], base: [95, 105], max: [125, 145] },
  R8B:  { far: [4, 4.8], base: [65, 85], max: [75, 95] },
  R8X:  { far: [6.02, 7.2], base: [95, 105], max: [155, 175] },
  R9:   { far: [7.52, 9.02], base: [105, 135], max: [145, 185], baseN: [95, 135], maxN: [135, 185], tower: 1 },
  R9A:  { far: [7.52, 9.02], base: [105, 135], max: [145, 185], baseN: [95, 135], maxN: [135, 185] },
  R9D:  { far: [9, 10.8], base: [125, 155], max: [175, 215], tower: 1 },
  R9X:  { far: [9, 10.8], base: [125, 155], max: [175, 215], baseN: [125, 155], maxN: [165, 215] },
  R10:  { far: [10, 12], base: [155, 155], max: [215, 235], baseN: [125, 155], maxN: [185, 235], tower: 1 },
  R10A: { far: [10, 12], base: [155, 155], max: [215, 235], baseN: [125, 155], maxN: [185, 235] },
  R11:  { far: [12, 15], base: [155, 155], max: [255, 325], tower: 1 },
  R11A: { far: [12, 15], base: [155, 155], max: [255, 325] },
  R12:  { far: [15, 18], base: [155, 155], max: [325, 395], tower: 1 },
};
const homes = k => ({ ...R[k], kind: "homes" });
const office = (far, o) => ({ far: [far, far], kind: "offices", ...o });
const loft = (far, o) => ({ far: [far, far], kind: "workspace", ...o });
const fix = (b, m) => ({ base: [b, b], max: [m, m] });
const S30 = { sep: [30, 1, 1] }, S60 = { sep: [60, 2.7, 5.6] }, S85 = { sep: [85, 2.7, 5.6] }, T2 = { ...S85, tower: 2 };
/* houses, and the small apartment buildings allowed in the same districts on larger lots near transit ("qualifying residential sites") */
const house = (type, far, front, lot, o) => ({ kind: "homes", name: "Houses", house: type, far: [far, far], base: [25, 25], max: [35, 35], front, side: 5, lot, cov: .6, fam: 2, ...o });
const near = (far, front, b, m) => ({ kind: "homes", name: "Near transit", far: [far, far], ...fix(b, m), front, transit: 1 });
const flat = (far, front, b, m, o) => ({ kind: "homes", name: "Any lot", far: [far, far], ...fix(b, m), front, ...o });
const ZONES = [
  ["R1-1", "Big lots, one-family houses", [house("detached", .75, 20, [7125, 75], { side: 8, cov: .4, fam: 1 }), near(1, 20, 35, 35)]],
  ["R1-2", "One-family houses with wide yards", [house("detached", .75, 20, [4750, 50], { side: 8, cov: .4, fam: 1 }), near(1, 20, 35, 35)]],
  ["R2", "One-family houses", [house("detached", .75, 15, [2850, 30], { cov: .4, fam: 1 }), near(1, 15, 35, 35)]],
  ["R2A", "One-family houses", [house("detached", .75, 15, [2850, 30], { cov: .4, fam: 1 }), near(1, 15, 35, 35)]],
  ["R2X", "Larger one-family houses", [house("detached", 1, 15, [2850, 30], { cov: 1, fam: 1 }), near(1, 15, 35, 35)]],
  ["R3A", "One- and two-family houses", [house("detached", .75, 10, [2375, 25], { cov: 1 }), near(1, 10, 35, 35)]],
  ["R3X", "One- and two-family houses", [house("detached", .75, 10, [2850, 30], { cov: 1 }), near(1, 10, 35, 35)]],
  ["R3-1", "Detached or paired houses", [house("semi", .75, 15, [1700, 18], { cov: .5 }), near(1, 15, 35, 35)]],
  ["R3-2", "Houses and small apartments", [flat(.75, 15, 35, 35, { small: house("semi", .75, 15, [1700, 18], { cov: .5 }) }), near(1, 15, 35, 35)]],
  ["R4A", "One- and two-family houses", [house("detached", 1, 10, [2375, 25]), near(1.5, 10, 35, 45)]],
  ["R4-1", "Detached or paired houses", [house("semi", 1, 10, [1700, 18]), near(1.5, 10, 35, 45)]],
  ["R4", "Houses and small apartments", [flat(1, 10, 35, 35, { small: house("semi", 1, 10, [1700, 18]) }), near(1.5, 10, 35, 45)]],
  ["R4B", "Low rowhouses", [flat(1, 5, 25, 25, { fam: 2 }), near(1.5, 5, 35, 45)]],
  ["R5A", "Larger two-family houses", [house("detached", 1.5, 10, [2375, 25]), near(2, 10, 45, 55)]],
  ["R5", "Rowhouses and small apartments", [flat(1.5, 10, 35, 45), near(2, 10, 45, 55)]],
  ["R5B", "Three-story rowhouses", [flat(1.5, 5, 35, 35), near(2, 5, 45, 55)]],
  ["R5D", "Four-story apartments", [flat(2, 5, 45, 45), near(2, 5, 45, 55)]],
].map(([z, t, uses]) => ({ g: "Houses", z, t, uses })).concat([
  ["R6", "Midrise, taller on wide streets"], ["R6-1", "Midrise"], ["R6B", "Brownstone scale"], ["R6A", "Midrise"], ["R6D", "Low midrise"], ["R7-1", "Midrise, taller on wide streets", "R7"], ["R7-2", "Midrise, taller on wide streets", "R7"], ["R7A", "Midrise"], ["R7B", "Low midrise"], ["R7D", "Taller midrise"], ["R7X", "Taller midrise"], ["R8", "Large, taller on wide streets"], ["R8A", "Big apartment block"], ["R8B", "Side-street apartments"], ["R8X", "Tall apartment block"],
].map(([z, t, k]) => ({ g: "Apartments", z, t, uses: [homes(k || z)] })), [
  ["R9", "Tower or high-rise"], ["R9A", "High-rise, capped"], ["R9D", "Tower on a tall base"], ["R9X", "High-rise, capped"], ["R10", "Tower"], ["R10A", "High-rise, capped"], ["R10X", "Tower on a tall base", "R10"], ["R11", "Tall tower"], ["R11A", "High-rise, capped"], ["R12", "Tallest homes"],
].map(([z, t, k]) => ({ g: "Towers", z, t, uses: [homes(k || z)] })), [
  ["C1-6A", "Shops under midrise homes", [homes("R7A"), office(2, fix(75, 85))]], ["C1-9", "Shops under towers", [homes("R10"), office(2, S85)]], ["C3", "Waterfront recreation", [office(.5, S30), flat(.75, 15, 35, 35, { name: "" })]],
  ["C4-1", "Shopping center", [office(1, S30), flat(1.5, 10, 35, 45, { name: "" })]], ["C4-2", "Neighborhood center", [homes("R6"), office(3.4, S60)]], ["C4-2A", "Neighborhood center", [homes("R6A"), office(3, fix(65, 75))]], ["C4-3", "Neighborhood center", [homes("R6"), office(3.4, S60)]], ["C4-3A", "Neighborhood center", [homes("R6A"), office(3, fix(65, 75))]],
  ["C4-4", "Borough shopping street", [homes("R7"), office(3.4, S60)]], ["C4-4A", "Shops, homes, offices", [homes("R7A"), office(4, fix(75, 85))]], ["C4-4D", "Shops, homes, offices", [homes("R8A"), office(3.4, fix(95, 125))]], ["C4-5D", "Shops, homes, offices", [homes("R7D"), office(4.2, fix(85, 105))]], ["C4-5X", "Shops, homes, offices", [homes("R7X"), office(4, fix(95, 125))]], ["C4-6", "Shops under towers", [homes("R10"), office(3.4, S85)]], ["C4-7", "Uptown tower district", [homes("R10"), office(10, T2)]],
  ["C5-1", "Avenue shops and homes", [homes("R10"), office(4, S85)]], ["C5-2", "Office tower", [office(10, T2), homes("R10")]], ["C5-3", "Midtown scale", [office(15, T2), homes("R10")]],
  ["C6-1", "Mixed downtown", [office(6, S85), homes("R7")]], ["C6-2", "Mixed downtown", [homes("R8"), office(6, S85)]], ["C6-2A", "Midrise downtown", [homes("R8A"), office(6, fix(95, 125))]], ["C6-3A", "High-rise downtown", [homes("R9A"), office(6, { base: [105, 105], max: [145, 145], baseN: [95, 95], maxN: [135, 135] })]], ["C6-3X", "High-rise downtown", [homes("R9X"), office(6, { base: [125, 125], max: [175, 175], baseN: [125, 125], maxN: [165, 165] })]],
  ["C6-4", "Downtown tower", [office(10, T2), homes("R10")]], ["C6-4A", "High-rise downtown", [homes("R10A"), office(10, { base: [155, 155], max: [215, 215], baseN: [125, 125], maxN: [185, 185] })]], ["C6-6", "Midtown scale", [office(15, T2), homes("R10")]], ["C6-11", "New high-density center", [homes("R11"), office(12, T2)]], ["C6-12", "Densest mixed center", [homes("R12"), office(15, T2)]],
  ["C8-1", "Car repair and storage", [loft(1, S30)]], ["C8-2", "Car repair and storage", [loft(2, S60)]], ["C8-4", "Showrooms and workshops", [loft(5, S85)]],
].map(([z, t, uses]) => ({ g: "Commercial", z, t, uses })), [
  ["M1-1", "One or two floors", loft(1, S30)], ["M1-2", "Low industrial", loft(2, S60)], ["M1-3", "Loft", loft(5, T2)], ["M1-4", "Low industrial", loft(2, { ...S60, tower: 2 })], ["M1-5", "Loft", loft(5, T2)], ["M1-6", "Loft and office tower", loft(10, T2)],
  ["M1-1A", "Low workshop", loft(2, fix(45, 65))], ["M1-2A", "Low loft", loft(3, fix(65, 95))], ["M1-3A", "Loft", loft(4, fix(95, 125))], ["M1-4A", "Midrise loft", loft(5, fix(125, 155))], ["M1-5A", "Midrise loft", loft(6.5, fix(155, 205))], ["M1-6A", "Loft tower", loft(8, fix(155, 245))], ["M1-7A", "Loft tower", loft(10, fix(155, 325))], ["M1-8A", "Office tower, no height cap", loft(12, { ...fix(155, 1400), tower: 1 })], ["M1-9A", "Office tower, no height cap", loft(15, { ...fix(155, 1400), tower: 1 })],
  ["M2-1", "Medium industry", loft(2, S60)], ["M2-1A", "Medium industry", loft(2, fix(45, 65))], ["M3-1", "Heavy industry", loft(2, S60)], ["M3-1A", "Heavy industry", loft(2, fix(45, 65))],
].map(([z, t, u]) => ({ g: "Industrial", z, t, uses: [u] })), [
  ["M1-1/R6A", "R6A", 1, 65, 75], ["M1-2/R5B", "", 2, 30, 35], ["M1-2/R6A", "R6A", 2, 65, 75], ["M1-2/R6B", "R6B", 2, 45, 55], ["M1-2/R7A", "R7A", 2, 75, 85], ["M1-4/R6A", "R6A", 2, 65, 75], ["M1-4/R6B", "R6B", 2, 45, 55], ["M1-4/R7A", "R7A", 2, 75, 85], ["M1-4/R7D", "R7D", 2, 85, 105], ["M1-4/R7X", "R7X", 2, 95, 125], ["M1-5/R7X", "R7X", 5, 95, 125], ["M1-5/R9", "R9", 5, 105, 145], ["M1-5/R10", "R10", 5, 155, 215], ["M1-6/R10", "R10", 10, 155, 215], ["M1-8A/R11", "R11", 12], ["M1-8A/R12", "R12", 12], ["M1-9A/R12", "R12", 15],
].map(([z, k, far, b, m]) => ({ g: "Mixed", z, t: "Homes or workspace", uses: [k ? homes(k) : flat(1.5, 5, 35, 35, { name: "" }), loft(far, b ? fix(b, m) : { ...fix(155, 1400), tower: 1 })] })));
if (typeof module !== "undefined") module.exports = { ZONES };
