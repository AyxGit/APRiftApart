/* Epic 3.630.1.0. A1's arena reward uses a PickupVanity component. Its
 * collection callback passes the bundle at +0xb44 to the vanity manager.
 * This is separate from the script action and from rg_vanity (AP grants).
 * Only the pickup's grant is withheld. The caller owns the pickup sequence. */
#define APB_MAGIC 0x174u
#define APB_HERO  0x178u
#define APB_HELD  0x17cu
#define APB_V1    0x31425041u
#define APB_BOOTS 0x9cbc9c624bf57a98ull
#define APB_PICKUP 0x8f8690u
#define APB_SLOT   0x2fa0ea8u

/* Check the full pickup method, including the call to GiveBundle, and
 * require its original class entry. Never replace another mod's handler. */
static int ap_arena_verify(const u8 *base, u64 image_base) {
    u32 hash = 2166136261u;
    if (RVA_VANITY_GIVE_BUNDLE != 0x87f910u) return 0;
    for (u32 i = 0; i < 0x6bu; ++i)
        hash = (hash ^ base[APB_PICKUP + i]) * 16777619u;
    return hash == 0x4f2fbb25u && *(const u64 *)(base + APB_SLOT) == image_base + APB_PICKUP;
}

/* No mailbox response can grant an item. The bridge reads the counter
 * and records the original armor location using its normal deduplication. */
static int ap_arena_hold(volatile u8 *mb, u64 bundle, u32 hero) {
    if (bundle != APB_BOOTS || !hero || RG_U32(mb, APB_HERO) != hero ||
        RG_U32(mb, APB_MAGIC) != APB_V1 || RG_U32(mb, MB_STATUS) != RG_STATUS_READY ||
        RG_U32(mb, MB_ARMOR_HOOK) != RG_ARMOR_HOOK_ON) return 0;
    RG_U32(mb, APB_HELD) = RG_U32(mb, APB_HELD) + 1;
    return 1;
}

/* The bridge lists the active slot's randomized armor in the normal
 * armor table. Feed physical pickups to the same ring as scripted ones.
 * Keep the entry through repeated callbacks. Lua removes it when both
 * the location and the item are accounted for. AP gives bypass this path. */
static int ap_armor_hold(volatile u8 *mb, u64 bundle) {
    if (RG_U32(mb, APB_MAGIC) != APB_V1 || RG_U32(mb, MB_STATUS) != RG_STATUS_READY ||
        RG_U32(mb, MB_ARMOR_HOOK) != RG_ARMOR_HOOK_ON || rg_armor_find(mb, bundle) < 0) return 0;
    rg_armor_note(mb, bundle, RG_ARMOR_INTERCEPTED);
    return 1;
}

#ifdef AP_ARENA_EPIC
typedef void (*ap_pickup_fn)(const u8 *pickup, void *actor);
static ap_pickup_fn ap_original_pickup;

static void ap_arena_pickup(const u8 *pickup, void *actor) {
    rg_state *s = &g_state;
    volatile u8 *mb = s->mailbox;
    int held = 0;
    if (pickup && actor && (RG_U32(mb, APB_HERO) || RG_U32(mb, MB_ARMOR_ON))) {
        __try {
            u64 bundle = (u64)*(const u32 *)(pickup + 0xb44) | ((u64)*(const u32 *)(pickup + 0xb48) << 32);
            const u32 *hero = (const u32 *)(s->base + RVA_HERO_HANDLE);
            if (*hero && s->resolve_handle(hero) == actor) {
                held = bundle == APB_BOOTS ? ap_arena_hold(mb, bundle, *hero) : ap_armor_hold(mb, bundle);
            }
        } __except (1) {
            RG_U32(mb, APB_HERO) = 0;
            RG_U32(mb, APB_MAGIC) = 0;
        }
    }
    if (!held) ap_original_pickup(pickup, actor);
}

/* Called inside the v0.75 helper's existing startup installation pass. */
static void ap_arena_init(rg_state *s) {
    DWORD old = 0, previous;
    ap_pickup_fn *entry = (ap_pickup_fn *)(s->base + APB_SLOT);
    if (!s->vanity_ok || RG_U32(s->mailbox, MB_ARMOR_HOOK) != RG_ARMOR_HOOK_ON ||
        !ap_arena_verify(s->base, (u64)s->base)) return;
    if (!VirtualProtect(entry, sizeof(*entry), PAGE_READWRITE, &old)) return;
    ap_original_pickup = *entry;
    *entry = ap_arena_pickup;
    VirtualProtect(entry, sizeof(*entry), old, &previous);
    RG_U32(s->mailbox, APB_MAGIC) = APB_V1;
}
#endif
