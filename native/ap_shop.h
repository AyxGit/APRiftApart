/* APRiftApart extension to RatchetRA v0.75's helper. See THIRD_PARTY_NOTICES.md.
 * The stock v7 mailbox has unused space between the scene fields and the armor
 * table. This channel is independent of gives, config lookups and mission calls.
 * No game code or message pointer is replaced for shop purchases. */
#define AP_MAGIC  0x138
#define AP_REQ    0x13c
#define AP_DONE   0x140
#define AP_RESULT 0x144
#define AP_HERO   0x148
#define AP_INTENT 0x14c
#define AP_ITEM   0x150
#define AP_REPAIR 0x158
#define AP_REPAIR_V1 0x31525041u /* APR1 */
#define AP_SHOP_V1 0x31575041u  /* APW1 */
#define AP_REMOVE_HANDLER (RVA_ADD_TO_INVENTORY_HANDLER + 0x280u)
#define AP_REMOVE_MESSAGE (RVA_ADD_TO_INVENTORY_MSG + 0x2d8u)

/* The 16 vendor locations and the skipped parade's one-bolt Burst Pistol. */
static const u64 ap_shop_items[] = {
    0x87AB40964DA66DDAull, 0x9270599F5245473Bull, 0x8B01A641F040FBDAull, 0x9250094F260E9ECBull,
    0xBAFBBD3EEC9C28C0ull, 0x9B8612453FB9E793ull, 0xA6CE79F243EE4A69ull, 0x864AF50640390CBFull,
    0xBD3106CBF2BE0272ull, 0x8D632A5622511F00ull, 0xBEFC4010377C182Dull, 0xB511407E34E7C680ull,
    0xAC67940BC647D31Dull, 0x9B796AD62C177AF8ull, 0xBABDC6D333078653ull, 0xB29993DA27515A36ull,
    0xB33FB3994F5E7EC3ull
};

/* Only explicit local repairs can also remove the five AP gadgets,
 * Bouncer, Pixelizer and RYNO 8. No story abilities or restored gear. */
static const u64 ap_repair_extra[] = {
    0x9F87252AB8F3CF6Cull, 0xBDF624AF87896CE9ull, 0x842E8D8EFE349E00ull,
    0x9AB06529F129A923ull, 0x98F2996246EB8469ull,
    0x81FA2B260E7D7FCDull, 0x8B712ADD01660024ull, 0xB1740E5EC0A2BF83ull
};

/* On 3.630.1.0 the remove action has the same body as the verified add
 * action. All seven relative operands move with the handler. Only the reference
 * at byte 89 has a different destination. Compare the entire expected body. */
static int ap_shop_verify(const u8 *base) {
    static const u32 offsets[] = {25, 47, 52, 89, 125, 139, 153};
    const u8 *remove = base + AP_REMOVE_HANDLER;
    u32 pos = 0;
    for (u32 i = 0; i < sizeof offsets / sizeof offsets[0]; i++) {
        u32 off = offsets[i];
        if (!rg_bytes_equal(remove + pos, RG_EXPECTED_HANDLER + pos, off - pos)) return 0;
        u32 delta = (off == 89 ? 0x2d8u : 0) - 0x280u;
        u32 operand = 0;
        for (u32 j = 0; j < 4; j++) operand |= (u32)RG_EXPECTED_HANDLER[off + j] << (8 * j);
        operand += delta;
        for (u32 j = 0; j < 4; j++) if (remove[off + j] != (u8)(operand >> (8 * j))) return 0;
        pos = off + 4;
    }
    return rg_bytes_equal(remove + pos, RG_EXPECTED_HANDLER + pos, sizeof RG_EXPECTED_HANDLER - pos);
}

static int ap_shop_enabled;
static void ap_shop_init(rg_state *s) {
    ap_shop_enabled = ap_shop_verify(s->base);
    if (ap_shop_enabled) {
        RG_U32(s->mailbox, AP_MAGIC) = AP_SHOP_V1;
        RG_U32(s->mailbox, AP_REPAIR) = AP_REPAIR_V1;
    }
}

static u32 ap_shop_remove(rg_state *s, u64 item, u32 hero, u32 intent) {
    if (!hero) return 2;
    int allowed = 0;
    for (u32 i = 0; i < sizeof ap_shop_items / sizeof ap_shop_items[0]; i++)
        if (item == ap_shop_items[i]) allowed = 1;
    if (intent == AP_REPAIR_V1) {
        for (u32 i = 0; i < sizeof ap_repair_extra / sizeof ap_repair_extra[0]; i++)
            if (item == ap_repair_extra[i]) allowed = 1;
    } else if (intent != 0) return 2;
    if (!allowed) return 2;
    u64 message = *(u64 *)(s->base + AP_REMOVE_MESSAGE);
    if (!message) return 2;
    struct { u64 item; u32 count; } payload = {item, 1};
    s->send(1, message, &hero, 1, &payload, 12);
    return 1; /* dispatched, not proof that the UI or save has updated */
}

static void ap_shop_pump(rg_state *s) {
    volatile u8 *mb = s->mailbox;
    if (!ap_shop_enabled || RG_U32(mb, MB_STATUS) != RG_STATUS_READY) return;
    u32 req = RG_U32(mb, AP_REQ);
    if (req == RG_U32(mb, AP_DONE)) return;
    u32 result;
    __try {
        u32 intent = RG_U32(mb, AP_INTENT);
        RG_U32(mb, AP_INTENT) = 0;
        result = ap_shop_remove(s, RG_U64(mb, AP_ITEM), RG_U32(mb, AP_HERO), intent);
    } __except (1) {
        result = 3;
    }
    RG_U32(mb, AP_RESULT) = result;
    RG_U32(mb, AP_DONE) = req;
}
