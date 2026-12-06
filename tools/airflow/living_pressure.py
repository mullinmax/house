"""Living room + loft pressure with the barn doors and the hall pocket door shut, and what a transfer path needs.
Orifice flow: Q = Cd * A * sqrt(2 dP / rho). Areas are ASSUMED typical gaps."""
import math
rho = 1.2
CFM = 0.000471947
Q = (61 + 61 + 76) * CFM          # living 1, living 2, loft at their balanced targets (duct_balance.py), m3/s
IN2 = 0.0254 ** 2
def area(w_in, gap_in): return w_in * gap_in * IN2
cases = {
  'loose barn doors (3/4 in under, 3/4 in off the wall, 1/2 in between leaves)': [
      (area(72, 0.75), 0.65), (area(92.5, 0.5), 0.6), (area(2 * 92.5 + 72, 0.75), 0.35)],
  'snug barn doors (1/2 in under, 1/2 in off the wall, 1/4 in between, brush seals at the edges)': [
      (area(72, 0.5), 0.65), (area(92.5, 0.25), 0.6), (area(2 * 92.5 + 72, 0.5), 0.15)],
}
pocket = [(area(32, 0.75), 0.65), (area(2 * 96 + 32, 0.125), 0.5)]     # 3/4 in undercut, 1/8 in around a pocket door
for name, parts in cases.items():
    Aeff = sum(a * cd for a, cd in parts + pocket)
    dp = rho / 2 * (Q / Aeff) ** 2
    F = dp * 1.83 * 2.36                                              # one leaf 36 x 93 in
    print('%s\n   effective leak area %.0f sq in, room pressure %.2f Pa, push on one leaf %.1f N (%.2f lb)' % (
        name, Aeff / IN2, dp, F, F / 4.448))
# what a transfer path must provide for 3 Pa and for 1 Pa with the doors snug
for target in (3.0, 1.0):
    Aneed = Q / math.sqrt(2 * target / rho)
    print('effective area for %.0f Pa with no door gaps at all: %.0f sq in (about %.0f sq in of grille face at Cd 0.6, %.2f sq in per cfm)' % (
        target, Aneed / IN2, Aneed / IN2 / 0.6, Aneed / IN2 / 0.6 / (Q / CFM)))
print('supply into living + loft: %.0f cfm' % (Q / CFM))
