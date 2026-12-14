/* Test-only library for tools/helper_check.py: RatchetRA's rando_give.dll checks, compiled from a
 * rando_give_core.h (the include path picks which one), run against an exe image the caller has mapped.
 * Freestanding like rando_give.dll itself: no C runtime, no imports. */
#include "rando_give_core.h"
#include "../native/ap_shop.h"
#include "../native/ap_arena.h"

void *memset(void *d, int c, unsigned long long n) {
	u8 *p = d;
	while (n--) {
		*p++ = (u8)c;
	}
	return d;
}

void *memcpy(void *d, const void *s, unsigned long long n) {
	u8 *p = d;
	const u8 *q = s;
	while (n--) {
		*p++ = *q++;
	}
	return d;
}

/* bit 0: rg_verify (items), bit 1: rg_verify_missions, bit 2: rg_verify_vanity (armor),
 * bit 3: shop, bit 4: Epic arena pickup, bits 8-10: mission state, levels, travel */
__declspec(dllexport) u32 hc_verify(u8 *base) {
	rg_state s;
	u32 r = 0;
	memset(&s, 0, sizeof s);
	s.base = base;
	if (rg_verify(base)) {
		r |= 1;
		if (ap_shop_verify(base)) r |= 8;
	}
	if (rg_verify_missions(base)) {
		r |= 2;
		s.missions_ok = 1;
	}
	if (rg_verify_vanity(base)) {
		r |= 4;
		/* The offline image is mapped without relocations. */
		if (ap_arena_verify(base, 0x140000000ull)) r |= 16;
	}
	r |= rg_verify_v6(&s) << 8;
	return r;
}

/* the helper's two signature searches over one code section: out = { config matches, config target offset,
 * scene matches, scene target offset }, offsets from code */
__declspec(dllexport) void hc_scan(const u8 *code, u64 size, u64 *out) {
	u32 m1 = 0, m2 = 0;
	u8 *c = rg_find_config_manager(code, size, &m1);
	u8 *sc = rg_find_scene_manager(code, size, &m2);
	out[0] = m1;
	out[1] = c ? (u64)(c - code) : 0;
	out[2] = m2;
	out[3] = sc ? (u64)(sc - code) : 0;
}
