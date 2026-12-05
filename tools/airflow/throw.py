"""Register throw vs room length. Throw constant fitted to Shoemaker 904 (0 deg) catalog rows at 300-500 fpm core
velocity: T_v = K * Q / (V_t * sqrt(Ak)), K about 2.3 (at 50 fpm) for our low flows."""
import math
# Shoemaker 904 rows: size, Ak, cfm, T150, T100, T50
rows = [('10x6', .311, 93, 5, 6.5, 7.5), ('10x6', .311, 125, 7, 8, 10), ('10x6', .311, 156, 10, 11, 13),
        ('12x6', .362, 109, 6, 7, 8), ('12x6', .362, 145, 8, 9, 11), ('12x6', .362, 181, 10, 11.5, 14),
        ('14x6', .425, 128, 6, 7.5, 9), ('14x6', .425, 170, 9, 10, 12), ('14x6', .425, 213, 11, 12, 14.5),
        ('14x8', .580, 174, 7, 8, 10), ('14x8', .580, 232, 9, 10.5, 12.5), ('14x8', .580, 290, 12, 13, 17)]
K50 = sum(t50 * 50 * math.sqrt(ak) / q for _, ak, q, _, _, t50 in rows) / len(rows)
K100 = sum(t100 * 100 * math.sqrt(ak) / q for _, ak, q, _, t100, _ in rows) / len(rows)
print('K50 %.2f  K100 %.2f' % (K50, K100))
AK = {'10x6': .311, '12x6': .362, '14x6': .425, '14x8': .580, '12x4': .24, '10x4': .20, '8x4': .16, '10x3': .14}
regs = [  # room, size, cfm, L (ft, grille to the opposite wall along the throw), note
    ('North bedroom', '12x6', 62, 10.2, 'high sidewall, throws north'),
    ('Study', '14x6', 94, 10.2, 'high sidewall, throws north'),
    ('Master bedroom', '14x8', 113, 14.5, 'high sidewall, throws north'),
    ('Living room 1', '10x6', 59, 11.75, 'high sidewall at 9.5 ft, throws south'),
    ('Living room 2', '12x6', 63, 11.75, 'high sidewall at 9.5 ft, throws south'),
    ('Family room (each)', '14x6', 93, 16.3, 'high sidewall, throws south'),
    ('Kitchen/dining (each)', '14x6', 96, 16.3, 'high sidewall, throws south'),
]
print('%-22s %-5s %4s %5s %6s %6s %7s %7s' % ('room', 'size', 'cfm', 'fpm', 'T50', 'L', 'T50/L', 'need T50'))
for r, sz, q, L, note in regs:
    ak = AK[sz]; t50 = K50 * q / (50 * math.sqrt(ak))
    print('%-22s %-5s %4d %5.0f %6.1f %6.1f %7.2f  %4.0f-%2.0f' % (r, sz, q, q / ak, t50, L, t50 / L, 1.3 * L, 2.0 * L))
print()
print('Smaller cores for the north bedroom (62 cfm):')
for sz in ('12x6', '10x4', '8x4', '10x3'):
    ak = AK[sz]; t50 = K50 * 62 / (50 * math.sqrt(ak))
    print('  %-5s %5.0f fpm  T50 %4.1f ft  T50/L %.2f' % (sz, 62 / ak, t50, t50 / 10.2))
