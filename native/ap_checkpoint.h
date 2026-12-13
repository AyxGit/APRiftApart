/* Epic 3.630.1.0 only. The pause menu checks the save manager, requests
 * its CURRENT checkpoint, and only then emits UIOptionsRestartCheckpointEvent.
 * The bridge supplies an expectation for comparison, never a destination.
 * Uses the last free words before RatchetRA's armor table at 0x180. */
#define CP_MAGIC    0x15cu
#define CP_REQ      0x160u
#define CP_DONE     0x164u
#define CP_RESULT   0x168u
#define CP_EXPECTED 0x16cu
#define CP_CURRENT  0x170u
#define CP_V1       0x31504341u

#define CP_GET_MANAGER 0x1990b80u
#define CP_CAN_RELOAD  0x1991be0u
#define CP_RELOAD      0x1993710u
#define CP_LAST        0x61160b4u
#define CP_UI_BRANCH   0x512e3e9u

/* FNV-1a over both menu branches and all bytes of the three functions
 * called directly. The branches include the RIP-relative data references. */
static int ap_checkpoint_verify(const u8 *base) {
    static const u32 spans[][3] = {
        {0x627b97u,      0x54u, 0x8123528bu},
        {0x6295b9u,      0x58u, 0x11a3b8f5u},
        {CP_GET_MANAGER, 0x08u, 0x6efe23e3u},
        {CP_CAN_RELOAD,  0x21u, 0x15e247ccu},
        {CP_RELOAD,     0x15au, 0x7e70ad5bu},
        {0x1924a00u,     0x15u, 0x27dd2303u}
    };
    for (u32 i = 0; i < sizeof spans / sizeof spans[0]; ++i) {
        u32 hash = 2166136261u;
        for (u32 j = 0; j < spans[i][1]; ++j)
            hash = (hash ^ base[spans[i][0] + j]) * 16777619u;
        if (hash != spans[i][2]) return 0;
    }
    return 1;
}

static int ap_checkpoint_enabled;
static void ap_checkpoint_init(rg_state *s) {
    ap_checkpoint_enabled = ap_checkpoint_verify(s->base);
    if (ap_checkpoint_enabled) RG_U32(s->mailbox, CP_MAGIC) = CP_V1;
}

static u32 ap_checkpoint_reload(u8 *base, u32 expected) {
    typedef void *(*manager_fn)(void);
    typedef u8 (*ready_fn)(void *);
    typedef u8 (*reload_fn)(void *, u32, u8);
    if (!expected || expected != RG_U32(base, CP_LAST)) return 2;
    void *manager = ((manager_fn)(base + CP_GET_MANAGER))();
    if (!manager || !((ready_fn)(base + CP_CAN_RELOAD))(manager)) return 3;
    /* A different UI state requires menu-specific work we cannot perform. */
    if (base[CP_UI_BRANCH]) return 3;
    u32 current = RG_U32(base, CP_LAST);
    if (current != expected) return 2;
    return ((reload_fn)(base + CP_RELOAD))(manager, current, 0) ? 1 : 4;
}

static void ap_checkpoint_pump(rg_state *s) {
    volatile u8 *mb = s->mailbox;
    if (!ap_checkpoint_enabled || RG_U32(mb, MB_STATUS) != RG_STATUS_READY) return;
    RG_U32(mb, CP_CURRENT) = RG_U32(s->base, CP_LAST);
    u32 req = RG_U32(mb, CP_REQ);
    if (req == RG_U32(mb, CP_DONE)) return;
    u32 expected = RG_U32(mb, CP_EXPECTED);
    RG_U32(mb, CP_EXPECTED) = 0;
    RG_U32(mb, CP_RESULT) = 0;
    RG_U32(mb, CP_DONE) = req; /* consume before calling, even on re-entry */
    __try {
        RG_U32(mb, CP_RESULT) = ap_checkpoint_reload(s->base, expected);
    } __except (1) {
        RG_U32(mb, CP_RESULT) = 5;
        RG_U32(mb, CP_MAGIC) = 0;
        ap_checkpoint_enabled = 0;
    }
}
