-- APRiftApart: the Archipelago bridge for RatchetRA (rivet_hook, Lua 5.4).
--
-- Put this file in <game folder>\scripts next to RatchetRA's scripts. rivet_hook loads scripts in name order, so it
-- runs after RatchetRA's 01-17 files. Installing it turns RatchetRA into an Archipelago game:
--
--   * The seed waits for the Archipelago client. With seed = "random" in 04_rando_settings.lua, RatchetRA's
--     companion asks for a seed; this file holds that request back until the client connects and names the seed
--     ("ap-<multiworld seed>-<slot>"), so RatchetRA's per-seed save belongs to one Archipelago slot.
--   * RatchetRA still generates its seed, because its hub (planet shuffle), shop and armor code run from it. This
--     file forces the settings Archipelago needs and empties the seed's starting inventory: everything you get comes
--     from the Archipelago server, starting items included.
--   * Every location RatchetRA detects (Gold Bolts, story missions, side activities, armor pods, Spybots, Lorbs)
--     goes through RANDO.collect. In Archipelago mode that call records the location as checked and pays nothing;
--     the client reads the checked locations and sends them to the server.
--   * The client hands received items over with ap_receive. They are given with RatchetRA's own RANDO.grant (and
--     its currency queue for Bolts and Raritanium), and the index of the last one given is saved in RatchetRA's
--     state, so the companion's save keeps it and nothing is given twice.
--
--   * 0.2.0: level-ups. The game's WeaponLevelUpEvent and HeroLevelUpBeginEvent become checks of Archipelago's own
--     ("weaponlevel:enforcer:3", "herolevel:4"), kept in RatchetRA's state next to the locations it checks. The
--     events count levels from 0, the checks from 1 like the game's screens (A.shown_level).
--   * 0.2.0: progressive weapons. "progressive:<weapon>" items: the first gives the weapon, each further one lets
--     it reach one more level, the last lifts the cap (and gives its Omega upgrade). See "progressive weapons" below.
--   * 0.2.0: multipliers. The game's LevelEconomyDataConfig holds its Bolts, Raritanium, weapon XP and hero XP
--     multipliers (normal and Challenge Mode). The slot's multipliers are written over the authored values with
--     rivet.config_set, again whenever a level load brings the config back with its authored values.
--   * 0.3.0: weapon XP items ("filler:xp:<amount>"), given through RatchetRA's own weapon XP rewards.
--   * 0.3.0: diagnostics for playtests. The bridge counts the game events it uses and keeps its last actions;
--     ap_report returns all of it with what it reads from the game, ap_debug writes every action to rivet.log.
--   * 0.4.0: shop checks. With the slot's shop_checks, Ms. Zurkon sells her own weapons (RatchetRA's shop is left as
--     the game has it) and the first purchase of each is a check of Archipelago's own ("vendor:enforcer"). When her
--     shop opens, the client lists what buying each weapon still for sale sends (ap_shop_info, ap_shop_lines).
--     The HUD cannot: the game holds HUD messages back while her screen is open.
--   * 0.4.0: DeathLink. Your deaths are counted for the client (ap_status deaths=), and ap_kill sends the hero a deadly
--     DamageRequest when someone else's death arrives. See "DeathLink" below.
--   * 0.4.4: the APW1 helper takes back a purchased weapon before processing later AP rewards.
--   * 0.4.5: queued item notices and explicit local recovery through the APR1 helper.
--
-- The client talks to this file through rivet_hook's pipe bridge ([bridge] enabled = true in rivet.toml) with
-- script.exec. Every function the client calls starts with ap_ and returns a string.

AP_BRIDGE = AP_BRIDGE or {}
local A = AP_BRIDGE
A.VERSION = "0.4.5"
A.PROTOCOL = 4
A.WRITTEN_FOR_KIT = "10.0.39"       -- RatchetRA v0.75

local function log(...) pcall(rivet.log, "[ap]", ...) end
A.log = log

-- ------------------------------------------------------------------------------------------------------------
-- diagnostics: the bridge's last actions (always kept, for ap_report) and, with ap_debug, every one in rivet.log
-- ------------------------------------------------------------------------------------------------------------
A.debug = false
A.NOTES_MAX = 60
A.notes = {}             -- the last A.NOTES_MAX actions, oldest first
A.seen = {}              -- event class -> { count = n, last = "Field=value, ..." }
function A.trace(...)
  local parts = {}
  for i = 1, select("#", ...) do parts[#parts + 1] = tostring((select(i, ...))) end
  local ok, t = pcall(rivet.time)
  local line = string.format("[%.1fs] %s", (ok and tonumber(t)) or 0, table.concat(parts, " "))
  A.notes[#A.notes + 1] = line
  if #A.notes > A.NOTES_MAX then table.remove(A.notes, 1) end
  if A.debug then log("[debug]", line) end
end
-- an event's fields as one line, nested tables flattened ("Destination.Position.X=10"), sorted, at most 400 chars
function A.describe(fields)
  local out = {}
  local function walk(t, prefix, depth)
    for k, v in pairs(t) do
      local name = prefix .. tostring(k)
      if type(v) == "table" and depth < 3 then walk(v, name .. ".", depth + 1)
      else out[#out + 1] = name .. "=" .. tostring(v) end
    end
  end
  if type(fields) == "table" then walk(fields, "", 0) end
  table.sort(out)
  local text = table.concat(out, ", ")
  return #text > 400 and (text:sub(1, 397) .. "...") or text
end
-- a game event the bridge uses, counted (with its fields) before anything is done with it
function A.saw(class, fields)
  local e = A.seen[class] or { count = 0 }
  A.seen[class] = e
  e.count = e.count + 1
  e.last = A.describe(fields)
  A.trace("event", class, e.last)
end

local R, DB, GEN = RANDO, RANDO_DATA, RANDO_GEN
if not (R and DB and GEN and R.collect and R.grant and GEN.generate and rando_use_seed) then
  log("RatchetRA's scripts are not loaded: the Archipelago bridge is off")
  function ap_status() return "protocol=" .. A.PROTOCOL .. ";state=no_ratchetra" end
  return
end
if R.KIT_VERSION ~= A.WRITTEN_FOR_KIT then
  log("written for RatchetRA kit " .. A.WRITTEN_FOR_KIT .. ", this is " .. tostring(R.KIT_VERSION) .. ": expect problems")
end

A.seed_text = nil        -- the seed the client asked for
A.options = {}           -- the slot's options, from the client
A.gen_error = nil        -- why RatchetRA could not make the seed

-- The inventory scan is needed for XP tracking too. Keep its diagnostic in
-- rivet.log without announcing it as an upgrade or suppressing real rewards.
A.original_say = A.original_say or R.say
function R.say(text, opts)
  if type(text) == "string" and (not RANDO_SEED or RANDO_SEED.ap) and
      (text:match("^Randomizer: Omega ready %- %d+ weapons found$")
       or (A.options.omega_weapons == false and text:match("^Randomizer: %d+ weapons found, Omega not trusted yet"))) then
    log(text)
    return
  end
  return A.original_say(text, opts)
end

-- ------------------------------------------------------------------------------------------------------------
-- RatchetRA settings an Archipelago seed needs (02_rando_generator.lua G.DEFAULTS). Placement settings are left
-- alone: RatchetRA's own placements are never paid out, only its runtime (hub, shop, armor) reads the seed.
-- ------------------------------------------------------------------------------------------------------------
function A.forced_settings()
  local o = A.options or {}
  return {
    hub = true,                         -- planet shuffle: Coordinates open the planets
    planet_locks = true,
    weapons = true,
    gadgets = true,
    armor = o.armor_pods ~= false,      -- armor pods are locations (rando_give.dll holds their pieces back)
    collectibles = o.collectibles ~= false,
    story_milestones = true,
    side_locations = true,
    include_arsenal_restored = o.arsenal_restored_weapons == true,
    omega_weapons = o.omega_weapons ~= false,
    -- every weapon is an Archipelago item: Ms. Zurkon's weapon slots are closed, unless her purchases are checks
    -- (shop_checks): then she sells her own weapons, as in the normal game (see A.apply_shop_settings)
    shop = o.shop_checks == true and "vanilla" or "shuffle",
    shop_weapons = 0,
    shop_bonus = false,
    weapon_xp = false,
    start_omega = 0,
    omega_early = false,
    exclude = "",
  }
end

-- ------------------------------------------------------------------------------------------------------------
-- RatchetRA's runtime also closes any slot whose weapon its own seed gives elsewhere (in a vanilla shop, the
-- Shatterbomb's): with shop checks every slot stays open. 04_rando_settings.lua's own value is kept otherwise.
function A.apply_shop_settings()
  if (A.options or {}).shop_checks == true and R.config then R.config.shop_close_slots = false end
end

-- ------------------------------------------------------------------------------------------------------------
-- the seed: only an Archipelago seed is made, and it starts with nothing
-- ------------------------------------------------------------------------------------------------------------
local generate = GEN.generate
function GEN.generate(seed_text, user, preset, yield)
  seed_text = tostring(seed_text or "")
  if seed_text:sub(1, 3) ~= "ap-" then
    A.gen_error = "Archipelago mode: set seed = \"random\" in 04_rando_settings.lua and connect the Archipelago client"
    log(A.gen_error, "(asked for seed " .. seed_text .. ")")
    return nil, A.gen_error
  end
  local merged = {}
  for k, v in pairs(user or {}) do merged[k] = v end
  for k, v in pairs(A.forced_settings()) do merged[k] = v end
  local seed, err, more = generate(seed_text, merged, preset, yield)
  if seed then
    seed.ap = { bridge = A.VERSION }
    seed.start = { items = {}, always = {}, bolts = 0, raritanium = 0 }
    A.gen_error = nil
    log("seed " .. seed_text .. " ready for Archipelago (fingerprint " .. tostring(seed.fingerprint) .. ")")
  else
    A.gen_error = tostring(err)
  end
  return seed, err, more
end

local spoiler = GEN.spoiler
function GEN.spoiler(seed)
  if type(seed) == "table" and seed.ap then
    return "Archipelago seed " .. tostring(seed.seed) .. ": the placements are on the Archipelago server.\n" ..
           "RatchetRA's own placements in this seed are never given out.\n"
  end
  return spoiler(seed)
end

-- the companion's seed request (seed = "random") waits for the client
local use_seed = rando_use_seed
function rando_use_seed(text)
  if RANDO_SEED then return RANDO_SEED.seed end
  if not A.seed_text then return "generating" end
  return use_seed(A.seed_text)
end

-- ------------------------------------------------------------------------------------------------------------
-- locations: recorded as checked, never paid
-- ------------------------------------------------------------------------------------------------------------
local collect = R.collect
function R.collect(lid, why)
  local S = R.state
  if not (RANDO_SEED and RANDO_SEED.ap and S) then return collect(lid, why) end
  if not RANDO_SEED.locations[lid] or S.collected[lid] then return false end
  local loc = DB.locations[lid]
  S.collected[lid] = true
  S.paid[lid] = true           -- RatchetRA never pays its own item here
  S.banked[lid] = nil
  R.mark_changed()
  A.trace("check", lid, "(" .. tostring(why or (loc and loc.trigger)) .. ")")
  R.history("location " .. lid .. " (" .. tostring(why or (loc and loc.trigger)) .. ") checked for Archipelago")
  R.say("Archipelago: " .. ((loc and loc.name) or lid), { type = "corner", duration = 3 })
  return true
end

-- ------------------------------------------------------------------------------------------------------------
-- items from the server
-- ------------------------------------------------------------------------------------------------------------
function A.ready()
  local S = R.state
  return RANDO_SEED ~= nil and RANDO_SEED.ap ~= nil and S ~= nil and S.started == true
end

-- Hold only the HUD messages while shopping. Item delivery and DeathLink
-- continue normally. Drop old messages when a different run starts.
local notices, next_notice, vendor_load = {}, 0, nil
local function item_notice(text)
  notices[#notices+1] = {state=R.state, text=text}
  A.trace("item notice", text)
end
local function show_notice()
  if vendor_load ~= (R.loads_seen or 0) then vendor_load = nil end
  if R.loading or vendor_load or not rivet.scene_ready() then return end
  while notices[1] and notices[1].state ~= R.state do table.remove(notices, 1) end
  if not notices[1] or rivet.time() < next_notice or A.state_name() ~= "ready" then return end
  R.say(notices[1].text, {type="corner", duration=3})
  table.remove(notices, 1)
  next_notice = rivet.time() + 3
end

function A.deliver(key, from, index, name)
  A.before_shop_reward(key)
  local prefix, received = "Archipelago: ", nil
  if type(from) == "string" and from ~= "" then
    received = function(label, detail)
      local item = (type(name) == "string" and name ~= "") and name or label
      item_notice("Received " .. item .. " from " .. from .. (detail and (" - " .. detail) or ""))
    end
  end
  A.trace("item", index, tostring(key), "from", tostring(from))
  local kind, amount = GEN.parse_filler(key)
  if kind == "xp" then return A.deliver_xp(amount, prefix, index, received) end
  if kind then
    local cur = DB.filler and DB.filler[kind] and DB.filler[kind].item
    local ok = cur and RANDO_REAL and RANDO_REAL.give_currency and RANDO_REAL.give_currency(cur, amount, "ap:" .. index)
    if ok and kind == "raritanium" then A.rari_given[#A.rari_given + 1] = { amount = amount, frame = A.frames } end
    local label = (cur and DB.items[cur] and DB.items[cur].name) or kind
    R.history(string.format("Archipelago item %d: %d %s%s", index, amount, label, ok and "" or " (not given: real items are off)"))
    local text = string.format("%d %s", amount, label)
    if received then received(text, ok and "payout queued" or "delivery unavailable")
    else R.say(prefix .. text, { type = "corner", duration = 3 }) end
    return true
  end
  if type(key) == "string" and key:sub(1, 12) == "progressive:" and A.receive_progressive(key, prefix, index, received) then
    return true
  end
  if DB.items[key] then
    R.grant(key, received ~= nil, prefix)
    A.shop_owned(key, "Archipelago item " .. index)
    if received then received(DB.items[key].name) end
    return true
  end
  log("RANDO-ERROR item " .. index .. " is unknown to this RatchetRA version: " .. tostring(key))
  R.say(prefix .. "an item this RatchetRA version does not know (" .. tostring(key) .. ")", { type = "corner", duration = 5 })
  return false
end


-- weapon XP (world 0.3.0): RatchetRA's own XP reward, queued in its state.xp_pending under "ap:<item index>".
-- 17_rando_omega.lua gives it to an Omega weapon you hold first, otherwise to the weapon you hold with the least
-- XP, and gives it again if a checkpoint load takes it back. Saved with RatchetRA's state, like its own rewards.
function A.deliver_xp(amount, prefix, index, received)
  local S = R.state
  local lid = "ap:" .. index
  S.xp_pending = S.xp_pending or {}
  if not (S.xp_done and S.xp_done[lid]) then S.xp_pending[lid] = amount end
  local O = RANDO_OMEGA
  local how = O and O.xp_request and O.xp_request(lid, amount)
  local note = (how == "queued" and "goes to a weapon you hold")
            or (how == "waits" and "given once your weapons are found")
            or (how == "off" and "not given: omega_runtime is off in 04_rando_settings.lua")
            or "not given: RatchetRA's 17_rando_omega.lua is not installed"
  A.trace("weapon XP", lid, amount, tostring(how))
  R.history(string.format("Archipelago item %d: %d weapon XP (%s)", index, amount, note))
  if received then received(amount .. " weapon XP", note)
  else R.say(prefix .. string.format("%d weapon XP - %s", amount, note), { type = "corner", duration = 4 }) end
  R.mark_changed()
  return true
end


-- ------------------------------------------------------------------------------------------------------------
-- level-ups: checks of Archipelago's own, in R.state.ap_levels (saved and merged like RatchetRA's own sets)
-- ------------------------------------------------------------------------------------------------------------
A.WEAPON_LEVEL_MAX = 10          -- Omega weapons go to 10; the world only has locations up to 5
A.HERO_LEVEL_MAX = 100
A.early_events = {}              -- level-ups seen before the save was restored: handled once it is
for _, set in ipairs({ "ap_levels", "ap_progressive", "ap_shop", "ap_removed", "ap_manual" }) do
  local known = false
  for _, name in ipairs(R.MERGE_SETS or {}) do if name == set then known = true end end
  if R.MERGE_SETS and not known then table.insert(R.MERGE_SETS, set) end
end

local function norm(text)
  text = tostring(text or ""):lower():gsub("^weapon_", ""):gsub("^wpn_", "")
  return (text:gsub("[^%a%d]", ""))
end
-- the weapon an event names ("WEAPON_PROTOSHOTGUN", "ProtoShotgun", "Enforcer", ...; a purchase also gives the
-- weapon's config id): RatchetRA's own purchase lookup first
function A.weapon_key(name, config)
  if type(name) == "table" then name = name.value or name.name end     -- a name as event.captures shows it
  if RANDO_SHOP and RANDO_SHOP.weapon_of_purchase then
    local ok, key = pcall(RANDO_SHOP.weapon_of_purchase, name, config)
    if ok and key then return key end
  end
  local n = norm(name)
  if n == "" then return nil end
  for key, it in pairs(DB.items) do
    local config_name = tostring(it.config or ""):match("wpn_(.-)_item%.config")
    if it.category == "weapon" and (norm(key:sub(8)) == n or norm(it.name) == n or norm(config_name) == n) then
      return key
    end
  end
  return nil
end
function A.weapon_label(key)
  return ((DB.items[key] and DB.items[key].name or key):gsub("%s*%(restored%)$", ""))
end

-- The events count levels from 0, the game's screens (and these checks) from 1. Seen in the game: the Enforcer, bought
-- at level 1, reached level 2 with WeaponLevelUpEvent PrevLevel=0 NewLevel=1; the Burst Pistol's level 3 came with
-- PrevLevel=1 NewLevel=2; Ratchet's first level-up (maximum health 100 -> 200) was HeroLevelUpBeginEvent Level=1.
A.EVENT_LEVEL_OFFSET = 1
function A.shown_level(event_level)
  local n = math.tointeger(tonumber(event_level))
  return n and n + A.EVENT_LEVEL_OFFSET or nil
end

-- every level from 2 up to `level` is reached (a level-up the bridge missed is counted with the next one)
function A.record_levels(prefix, level, label)
  local S = R.state
  if not (RANDO_SEED and RANDO_SEED.ap and S and A.ready()) then return 0 end
  S.ap_levels = S.ap_levels or {}
  local new = 0
  for n = 2, level do
    local lid = prefix .. n
    if not S.ap_levels[lid] then S.ap_levels[lid] = true; new = new + 1 end
  end
  if new > 0 then
    R.mark_changed()
    A.trace("level checks", prefix .. level, new, "new")
    R.history(string.format("%s reached level %d: checked for Archipelago", label, level))
    R.say(string.format("Archipelago: %s level %d", label, level), { type = "corner", duration = 3 })
  end
  return new
end

-- ------------------------------------------------------------------------------------------------------------
-- progressive weapons (option progressive_weapons): R.state.ap_progressive[<item index>] = "weapon:enforcer"
-- ------------------------------------------------------------------------------------------------------------
-- The slot's progressive_steps says how many copies each weapon has. Copy 1 gives the weapon, including the
-- Burst Pistol after the parade skip. Copy k < steps lets it reach level k, and the last copy lifts the cap to 5 or 10
-- with the Omega upgrade it also gives (when omega_weapons is on and the weapon has one).
--
-- THE CAP. The game's XP table (WeaponConfig.LevelList[].XPRequired) is an array of structs, which rivet_hook can
-- neither read nor write, so the cap works on the weapon's XP instead: RatchetRA's Omega module finds each weapon's
-- record (WeaponItemPrius.XP, +16 from its item id, the same write RatchetRA's own XP rewards use). When the game
-- reports a level (WeaponLevelUpEvent: NewLevel, CurrentXP), the XP it had then is where that level began. A weapon
-- at its cap is LOCKED at the start of its level: every A.CAP_EVERY frames its XP is set back to where the level
-- began, so it can't build up towards the next one, and XP earned while capped is lost (0.4.2: the first playtest
-- showed the old way, holding XP only after a level-up past the cap, let that level-up through, and the game keeps a
-- level it showed even when its XP is written back). Locking from the start of the level, a rollover needs a whole
-- level's XP between two looks. If one happens anyway, the XP goes back to where the capped level began and its level
-- check still waits for the copy. Without the Omega module's records (or with their layout not trusted) nothing is
-- written: weapons then level as normal and only the level checks wait for the copies.
A.CAP_EVERY = 10                 -- frames between looks at capped weapons
A.caps = { writes = 0, error = nil }

function A.progressive() return RANDO_SEED and RANDO_SEED.ap and tonumber((A.options or {}).progressive_weapons) == 1 end
function A.steps(w)
  local t = (A.options or {}).progressive_steps
  return type(t) == "table" and tonumber(t[w]) or nil
end
function A.copies(w)
  local n = 0
  for _, v in pairs(R.state and R.state.ap_progressive or {}) do if v == w then n = n + 1 end end
  return n
end
-- the highest level a weapon may reach now; nil: no cap
function A.cap(w)
  if not A.progressive() then return nil end
  local steps = A.steps(w)
  if not steps then return nil end
  local n = A.copies(w)
  if n >= steps then return nil end
  return math.max(n, 1)
end
function A.wxp(w)
  local S = R.state
  S.ap_wxp = S.ap_wxp or {}
  S.ap_wxp[w] = S.ap_wxp[w] or { level = 1, floor = 0, bank = 0 }
  return S.ap_wxp[w]
end

-- the weapon's XP, through RatchetRA's Omega module (nil: its records are not found or not trusted yet)
function A.xp_access()
  local O = RANDO_OMEGA
  if not (O and O.xp_holder and O.xp_write and O.inv and O.offset) then return nil, "no weapon records yet" end
  local ok, off = pcall(O.offset)
  if not (ok and off) then return nil, "weapon record layout not trusted yet" end
  if O.inv.route == "type data" and not O.inv.hero_owned then return nil, "weapon records not owned by the hero" end
  return O
end
function A.read_xp(w)
  local O = A.xp_access()
  if not O then return nil end
  local ok, h = pcall(O.xp_holder, w:sub(8))
  if ok and h and tonumber(h.xp) then return h.xp, h, O end
  return nil
end
function A.write_xp(w, value)
  local xp, h, O = A.read_xp(w)
  if not xp then return nil end
  local ok, after, err = pcall(O.xp_write, h, math.max(0, value) - xp)
  if ok and after then
    A.caps.writes = A.caps.writes + 1
    return after
  end
  A.caps.error = "XP write: " .. tostring(ok and err or after)
  return nil
end

-- a weapon at its cap: its XP back to where the capped level began (true: done or nothing to do; false: no access)
function A.lock(w)
  local st = A.wxp(w)
  local now = A.read_xp(w)
  if not now then return false end
  if now <= st.floor then return true end
  if A.write_xp(w, st.floor) then
    R.mark_changed()
    A.trace("locked", w, "XP", now, "->", st.floor)
    return true
  end
  return false
end
-- a level-up past the cap (a rollover between two looks)
function A.hold(w, level, xp)
  local st = A.wxp(w)
  st.hi = (st.hi and math.min(st.hi, xp)) or xp      -- the next level needs this much XP at most
  return A.lock(w)
end

function A.on_weapon_level(fields)
  fields = fields or {}
  local level = A.shown_level(fields.NewLevel)
  local key = A.weapon_key(fields.WeaponName)
  if not (key and level) then
    log("level-up of an unknown weapon:", tostring(fields.WeaponName), "level", tostring(fields.NewLevel))
    return 0
  end
  if not (RANDO_SEED and RANDO_SEED.ap and R.state) then return 0 end
  if not A.ready() then
    A.early_events[#A.early_events + 1] = { "weapon", fields }
    return 0
  end
  local repair = (R.state.ap_manual or {})[key]
  if repair == true or repair == "removed" then return 0 end
  level = math.min(level, A.WEAPON_LEVEL_MAX)
  local label = A.weapon_label(key)
  local cap = A.cap(key)
  local st = A.wxp(key)
  local xp = math.tointeger(tonumber(fields.CurrentXP)) or 0
  A.trace("weapon level-up", key, level, "xp", xp, "cap", tostring(cap), "level", st.level, "floor", st.floor)
  if cap and level > cap then
    if A.hold(key, level, xp) then
      R.say(string.format("Archipelago: %s is capped at level %d until its next Progressive item", label, cap),
            { type = "corner", duration = 4 })
      level = st.level                          -- back where the held level began
    else
      A.trace("cap not held (no XP access):", key, "stays at level", level, "in the game")
      st.seen = math.max(st.seen or 1, level)   -- the game keeps the level: checked once the cap allows it
      level = cap
      st.level = math.max(st.level, cap)
    end
  else
    st.level, st.floor = level, xp
  end
  return A.record_levels("weaponlevel:" .. key:sub(8) .. ":", level, label)
end

function A.on_hero_level(fields)
  local level = A.shown_level((fields or {}).Level)
  if not level then return 0 end
  if not A.ready() then
    if RANDO_SEED and RANDO_SEED.ap then A.early_events[#A.early_events + 1] = { "hero", fields } end
    return 0
  end
  return A.record_levels("herolevel:", math.min(level, A.HERO_LEVEL_MAX), "Hero")
end

-- ------------------------------------------------------------------------------------------------------------
-- Raritanium totals (world 0.4.0, option raritanium_checks): a check for every A.RARITANIUM_STEP collected,
-- "raritanium:<total>" in R.state.ap_levels. The total is the bridge's own, R.state.ap_raritanium: the NewRaritanium
-- of every GainRaritaniumEvent, so spending takes nothing back, except the Raritanium Archipelago gives (A.deliver
-- remembers each amount; its event is matched by amount: those are 50, 150 or 300, a crystal 1 or 2).
-- Seen in the game (3.630.1.0 Epic, 2026-12-12): a crystal sends PickupEvent, then about 100 frames later
-- GainRaritaniumEvent (broadcast) with NewRaritanium 1 or 2 and TotalRaritanium. Whether the Raritanium
-- RatchetRA gives sends that event too is not known: if it doesn't, its remembered amount expires unused.
-- ------------------------------------------------------------------------------------------------------------
A.RARITANIUM_STEP = 25
A.RARITANIUM_GIVEN_FRAMES = 36000  -- how long a given amount waits for its event (~10 minutes)
A.rari_given = {}                  -- { amount = ..., frame = ... } given by Archipelago, its event not seen yet

function A.on_raritanium(fields)
  local n = tonumber((fields or {}).NewRaritanium)
  if not (n and n > 0 and RANDO_SEED and RANDO_SEED.ap) then return 0 end
  n = math.floor(n + 0.5)
  for i = #A.rari_given, 1, -1 do
    local g = A.rari_given[i]
    if A.frames - g.frame > A.RARITANIUM_GIVEN_FRAMES then table.remove(A.rari_given, i) end
  end
  for i, g in ipairs(A.rari_given) do
    if g.amount == n then
      table.remove(A.rari_given, i)
      A.trace("Raritanium from Archipelago, not counted", n)
      return 0
    end
  end
  if not A.ready() then
    A.early_events[#A.early_events + 1] = { "raritanium", fields }
    return 0
  end
  local S = R.state
  S.ap_raritanium = (S.ap_raritanium or 0) + n
  R.mark_changed()
  return A.record_raritanium()
end

function A.record_raritanium()
  local S = R.state
  local limit = tonumber((A.options or {}).raritanium_checks) or 0
  if not (S and A.ready()) or limit < A.RARITANIUM_STEP then return 0 end
  S.ap_levels = S.ap_levels or {}
  local total, new, top = S.ap_raritanium or 0, 0, 0
  for amount = A.RARITANIUM_STEP, math.min(total, limit), A.RARITANIUM_STEP do
    local lid = "raritanium:" .. amount
    if not S.ap_levels[lid] then S.ap_levels[lid] = true; new = new + 1; top = amount end
  end
  if new > 0 then
    R.mark_changed()
    A.trace("raritanium checks", top, new, "new")
    R.history(string.format("collected %d Raritanium: checked for Archipelago", top))
    R.say(string.format("Archipelago: %d Raritanium collected", top), { type = "corner", duration = 3 })
  end
  return new
end

-- ------------------------------------------------------------------------------------------------------------
-- Ms. Zurkon's weapons (world 0.4.0, option shop_checks): the first purchase of each is a check of Archipelago's
-- own, "vendor:<weapon>", in R.state.ap_shop (saved and merged like ap_levels). Her shop is left as the game has it
-- (A.forced_settings, A.apply_shop_settings). Only an AP delivery entitles you to keep a purchased weapon.
-- Seen in the game (3.630.1.0, Epic): buying the Enforcer sent PurchaseWeaponEvent once (WeaponName
-- "WEAPON_PROTOSHOTGUN", WeaponConfig its config id) and VendorPurchaseEvent twice ("ProtoShotgun", one to each of her
-- two actors), so PurchaseWeaponEvent is the one counted.
-- ------------------------------------------------------------------------------------------------------------
A.shop_info = {}                 -- "vendor:enforcer" -> { text = what buying it sends, planet = ..., n = order }
A.shop_opens = 0                 -- times her shop opened in this game session (ap_status shop_opens=)
function A.shop_on()
  return RANDO_SEED ~= nil and RANDO_SEED.ap ~= nil and (A.options or {}).shop_checks == true
      and (not A.seed_text or RANDO_SEED.seed == A.seed_text)
end

local SELLS = {}
-- A purchase or an explicit local repair can request removal. The APW1
-- channel cannot consume a normal grant, a config lookup or a mission request.
-- Requests are transient. Loading a save must never take existing weapons.
local SHOP_MB = { magic=0x138, req=0x13C, done=0x140, result=0x144, hero=0x148, intent=0x14C, item=0x150, repair=0x158 }
local APR1 = 0x31525041
local function shop_write(addr, value, bytes)
  local data = {}
  for i = 1,bytes do
    data[i] = string.format("%02X", value & 255)
    value = value >> 8
  end
  assert(rivet.write(string.format("%X", addr), table.concat(data, " ")) ~= false, "shop write refused")
end

function A.shop_channel()
  local g = RANDO_REAL
  local addr = g and g.native and g.native.addr
  if addr and g.native.status == 1 and not g.native.dead and g.u32_at
      and g.u32_at(addr + SHOP_MB.magic) == 0x31575041 then
    return addr
  end
end

local function entitled(s, key)
  local w = key:sub(8)
  return s.inventory[key] or s.inventory["omega:" .. w] or (s.weapons or {})[w] or (s.omega or {})[w]
      or ((s.real or {})[key] or {}).status == "confirmed"
      or (RANDO_REAL.busy and RANDO_REAL.busy.item == key)
end

local function clear_purchase(s, key)
  -- RatchetRA learned this copy from the purchase. The eventual AP reward
  -- needs a fresh request, and may receive a different WeaponType.
  if s.real[key] and s.real[key].status == "owned" then s.real[key] = nil end
  for t, item in pairs(s.weapon_types or {}) do
    if item == key then s.weapon_types[t] = nil end
  end
  local g = RANDO_REAL
  if g.last_bought and g.last_bought.item == key then g.last_bought = nil end
  R.mark_changed()
end

function A.before_shop_reward(key)
  local s = R.state
  if type(key) ~= "string" then return end
  local w = key:match("^progressive:(.+)") or key:match("^omega:(.+)") or key:match("^weapon:(.+)")
  local item = w and ("weapon:" .. w)
  if s.ap_manual then s.ap_manual[item or key] = nil end
  if item and (s.ap_removed or {})[item] and not entitled(s, item) then clear_purchase(s, item) end
end

A.purchases = {}
A.shop_sent = 0
local function finish_purchase(job, error_text)
  table.remove(A.purchases, 1)
  if job.manual then return A.finish_repair(job, error_text) end
  if error_text then
    A.shop_error = tostring(error_text):gsub("[;=\r\n]", " "):sub(1,120)
    log("shop check recorded but the local weapon may remain:", job.key, A.shop_error)
    R.say("AP: could not take back " .. A.weapon_label(job.key) .. ". Check /report.", {type="corner", duration=6})
    return
  end
  local s = job.state
  if not entitled(s, job.key) then
    clear_purchase(s, job.key)
    s.ap_removed = s.ap_removed or {}
    s.ap_removed[job.key] = true
    if job.refund and RANDO_REAL.give_currency(DB.filler.bolts.item, job.refund, "shop refund " .. job.key) then
      R.say("Refunding " .. job.refund .. (job.refund == 1 and " bolt" or " bolts"), {type="corner", duration=5})
    end
  end
  A.shop_sent = A.shop_sent + 1
  A.trace("shop removal dispatched", job.key, job.req)
end

function A.purchase_tick()
  local job = A.purchases[1]
  if not job then return end
  if R.state ~= job.state or (not job.manual and not A.shop_on()) or A.state_name() ~= "ready" then
    if job.manual then return finish_purchase(job, "run changed") end
    table.remove(A.purchases, 1)
    return
  end
  local addr = A.shop_channel()
  if not addr then return finish_purchase(job, "AP shop helper unavailable") end
  local read = RANDO_REAL.u32_at
  if job.req then
    if read(addr + SHOP_MB.done) == job.req then
      local result = read(addr + SHOP_MB.result)
      if result == 1 then return finish_purchase(job) end
      return finish_purchase(job, "helper result " .. tostring(result))
    end
    if A.frames - job.frame > 120 then
      -- Retract an unconsumed request. Never send another on an uncertain outcome.
      local done = read(addr + SHOP_MB.done)
      if done and read(addr + SHOP_MB.req) == job.req then shop_write(addr + SHOP_MB.req, done, 4) end
      return finish_purchase(job, "helper timeout")
    end
    return
  end
  if not job.manual and entitled(job.state, job.key) then table.remove(A.purchases, 1); return end
  if R.loading or not rivet.scene_ready() or job.hero ~= rivet.hero() or job.load ~= R.loads_seen then
    return finish_purchase(job, "scene changed")
  end
  local req = read(addr + SHOP_MB.req)
  if not req or req ~= read(addr + SHOP_MB.done) then return finish_purchase(job, "shop channel busy") end
  if read(addr + SHOP_MB.repair) == APR1 then
    shop_write(addr + SHOP_MB.intent, job.manual and APR1 or 0, 4)
  elseif job.manual then
    return finish_purchase(job, "repair helper unavailable")
  end
  shop_write(addr + SHOP_MB.item, tonumber(DB.items[job.key].id, 16), 8)
  shop_write(addr + SHOP_MB.hero, job.hero, 4)
  job.req, job.frame = (req + 1) & 0xFFFFFFFF, A.frames
  shop_write(addr + SHOP_MB.req, job.req, 4) -- publish only after the complete payload
end

local function handle_purchase()
  local job = A.purchases[1]
  local ok, err = pcall(A.purchase_tick)
  if not ok and A.purchases[1] == job then finish_purchase(job, err) end
end

function A.take_purchase(key, refund)
  if entitled(R.state, key) then return end
  for _, job in ipairs(A.purchases) do if job.key == key and job.state == R.state then return end end
  local hero = rivet.hero()
  if not hero or hero == 0 then
    A.shop_error = "no active hero for shop removal"
    log(A.shop_error)
    return
  end
  local job = {key=key, hero=hero, state=R.state, load=R.loads_seen, refund=refund}
  A.purchases[#A.purchases+1] = job
  if #A.purchases == 1 then handle_purchase() end
end

function A.on_purchase(fields)
  fields = fields or {}
  local addition = A.weapon_added
  A.weapon_added = nil
  if not A.shop_on() then return 0 end
  local key = A.weapon_key(fields.WeaponName, fields.WeaponConfig)
  if not SELLS[key] and key ~= "weapon:burst_pistol" then
    log("purchase of an unknown weapon:", tostring(fields.WeaponName))
    return 0
  end
  if not A.ready() then
    A.early_events[#A.early_events + 1] = { "shop", fields }
    return 0
  end
  local S = R.state
  S.ap_shop = S.ap_shop or {}
  local lid = SELLS[key]
  -- On 3.630.1.0 the game posts WeaponAddedEvent just before PurchaseWeaponEvent.
  -- Don't refund duplicate notifications. Require a fresh addition for a repeat.
  local added = addition and addition.state == S and addition.load == R.loads_seen and A.frames - addition.frame <= 10
      and (S.weapon_types or {})[addition.type] == key
  if not lid or S.ap_shop[lid] then
    if added then A.take_purchase(key, lid and DB.items[key].price or 1) end
    return 0
  end
  S.ap_shop[lid] = true
  R.mark_changed()
  local label = A.weapon_label(key)
  A.trace("shop check", lid)
  R.history(string.format("bought the %s from Ms. Zurkon: checked for Archipelago", label))
  R.say("Archipelago: Ms. Zurkon's " .. label, { type = "corner", duration = 3 })
  A.take_purchase(key)
  return 1
end

-- A weapon of hers that reaches you before you buy it (from Archipelago, a Progressive copy, or any other way): her
-- shop then shows it owned, with a tick, and will not sell it (seen in the game on 2026-12-12 with the Enforcer), so
-- its check could never be bought. It is sent for you instead, as RatchetRA pays its own shop bonuses
-- (12_rando_shop.lua, H.owned_tick): at once for an item the bridge gives, and otherwise once RatchetRA's
-- RANDO_SHOP.owns has said the weapon is yours in two looks A.OWNED_EVERY frames apart.
A.VENDOR_WEAPONS = { "blackhole_storm", "bombardier", "buzz_blades", "cold_snap", "drillhound", "enforcer",
                     "glove_of_doom", "headhunter", "lightning_rod", "mr_fungi", "negatron_collider", "ricochet",
                     "shatterbomb", "topiary_sprinkler", "void_repulser", "warmonger" }   -- the world's vendor:<weapon>
A.OWNED_EVERY = 300              -- frames (~5 s)
A.owned_seen = {}                -- "vendor:<weapon>" -> frame it first read as yours
A.owned_sent = 0                 -- checks sent this way in this game session (ap_status shop_owned=)
for _, w in ipairs(A.VENDOR_WEAPONS) do SELLS["weapon:" .. w] = "vendor:" .. w end

-- Native purchase locks, 3.630.1.0. Leave MissionShow, ObjectiveShow, prices,
-- weapon IDs and upgrades untouched. The menu reads the actual unlock strings
-- as well as their hashes. Use an unreachable local requirement of EXACTLY the
-- original length. Never reassign a pointer, resize storage or edit save data.
do
  local vendor = "AE5CE1E22662E244"
  local names, original, hex, bytes = {}, {}, {}, {}
  names[DB.items["weapon:burst_pistol"].id:upper()] = "burst_pistol"
  for _, w in ipairs(A.VENDOR_WEAPONS) do names[DB.items["weapon:"..w].id:upper()] = w end
  for i=0,255 do
    local c, h = string.char(i), string.format("%02X",i)
    bytes[h], hex[c] = c, h
  end
  local function read(p,n)
    assert(p >= 0x10000 and p < 0x800000000000 and n <= 512, "bad vendor address")
    local data = rivet.read(string.format("%X",p),n):upper():gsub("%s",""):gsub("%x%x",bytes)
    assert(#data == n, "short vendor read")
    return data
  end
  local function write(p,data)
    local s = data:gsub(".",function(c) return hex[c].." " end)
    assert(rivet.write(string.format("%X",p),s:sub(1,-2)) ~= false and read(p,#data)==data, "vendor write failed")
  end
  local function u32(data,i) return (string.unpack("<I4",data,i+1)) end
  local function ptr(data,i) return (string.unpack("<I8",data,i+1)) end
  local function hash(s) return rivet.hash(s) & 0xffffffff end
  local function commit(changes)
    for _, c in ipairs(changes) do assert(read(c[1],#c[2])==c[2], "vendor changed") end
    for i,c in ipairs(changes) do
      local ok, err = pcall(write,c[1],c[3])
      if not ok then
        for j=i,1,-1 do pcall(write,changes[j][1],changes[j][2]) end
        error(err)
      end
    end
  end
  local function inspect(obj,active)
    local hdr = read(obj+0x48,16)
    local start, n, cap = ptr(hdr,0), u32(hdr,8), u32(hdr,12)
    assert(n==21 and cap>=n and cap<=256 and start%8==0, "unsupported vendor layout")
    local addresses, rows, vt, found = {}, {}, nil, 0
    for i=0,n-1,2 do
      local block = read(start+i*248,math.min(2,n-i)*248)
      for j=0,math.min(1,n-i-1) do
        local r = block:sub(j*248+1,j*248+248)
        vt = vt or ptr(r,0)
        assert(vt~=0 and ptr(r,0)==vt, "vendor stride changed")
        for off=40,88,16 do
          local p = ptr(r,off)
          addresses[p] = (addresses[p] or 0)+1
        end
        local w = names[string.format("%016X",ptr(r,20))]
        if w then
          local price = w=="burst_pistol" and 1 or DB.items["weapon:"..w].price
          assert(not rows[w] and u32(r,32)==price and r:sub(121,122)=="\0\0", "unexpected vendor item")
          rows[w] = {data=r, addr=start+(i+j)*248}
          found = found+1
        end
      end
    end
    assert(found==17, "incomplete vendor")
    local locked, changed, more = {}, false, false
    local s = R.state
    for w,row in pairs(rows) do
      local key, r = "weapon:"..w, row.data
      local want = active and (w=="burst_pistol" or (s.ap_shop or {})["vendor:"..w]==true)
          and not entitled(s,key)
      local m, o = u32(r,80), u32(r,96)
      assert(m>=9 and m<=32 and o>=18 and o<=64, "unknown unlock strings")
      local mission = "MIS_APCHK"..string.rep("_",m-9)
      local objective = "OBJ_AP_CHECKED_BUY"..string.rep("_",o-18)
      local is_locked = u32(r,84)==hash(mission) and u32(r,100)==hash(objective)
      if is_locked then locked[w]=true end
      if want~=is_locked then
        if changed then
          more = true
        else
          local changes, saved = {}, {}
          for _,field in ipairs({{72,mission,"MIS_"},{88,objective,"OBJ_"}}) do
            local off, tag, prefix = table.unpack(field)
            local p, size, digest = ptr(r,off), u32(r,off+8), u32(r,off+12)
            assert(addresses[p]==1, "shared vendor string")
            local old = read(p,size+1)
            assert(old:sub(-1)=="\0", "unterminated vendor string")
            old = old:sub(1,-2)
            assert(old:sub(1,4)==prefix and hash(old)==digest and (old==tag)==is_locked, "invalid unlock requirement")
            local new = want and tag or (original[w] or {})[off]
            assert(new and #new==size, "missing original requirement")
            saved[off] = old
            changes[#changes+1] = {p, old, new}
            changes[#changes+1] = {row.addr+off+12, string.pack("<I4",digest), string.pack("<I4",hash(new))}
          end
          if want then original[w]=saved end
          assert(read(obj+0x48,16)==hdr and read(row.addr,248)==r, "vendor reloaded")
          commit(changes)
          changed = true
          locked[w] = want or nil
          A.trace(want and "locked vendor row" or "restored vendor row",w)
        end
      end
    end
    A.shop_locked = locked
    return more
  end

  -- Rate limit idle checks. A purchase, receipt or level load forces a fresh lookup.
  -- Only one row is written per callback to stay inside the script frame budget.
  local next_try, pending, last_state, last_load, last_sent, last_received, last_active = 0
  function A.refresh_shop_locks()
    local g, s = RANDO_REAL, R.state
    if not (g and g.lookup_config and g.native_v5 and rivet.hash and rivet.read and s) then return end
    local active = A.shop_on() and A.state_name()=="ready"
    if not active and not next(original) then return end
    if R.loading or A.purchases[1] or (pending and A.frames-pending < 300) then return end
    if last_state==s and last_load==R.loads_seen and last_sent==A.shop_sent and last_received==s.ap_received
        and last_active==active and A.frames<next_try then return end
    if not rivet.scene_ready() or not g.native_v5() or g.busy or g.aux_busy then return end
    last_state, last_load, last_sent, last_received, last_active = s, R.loads_seen, A.shop_sent, s.ap_received, active
    next_try, pending = A.frames+180, A.frames
    local seq, load = pending, R.loads_seen
    g.lookup_config(vendor,function(obj,why)
      if pending~=seq then return end
      pending = nil
      if R.loading or R.state~=s or load~=R.loads_seen or not rivet.scene_ready()
          or active~=(A.shop_on() and A.state_name()=="ready") then next_try=0;return end
      if not obj then A.lock_error=why or "vendor not loaded";return end
      local ok, more = pcall(inspect,tonumber(obj,16),active)
      if not ok then
        if A.lock_error~=more then A.log("vendor lock skipped",more) end
        A.lock_error=more
        return
      end
      A.lock_error=nil
      if more then next_try=0 end
    end)
  end
end

function A.locked_names()
  local result = {}
  for w in pairs(A.shop_locked or {}) do result[#result+1] = w end
  table.sort(result)
  return table.concat(result,",")
end

function A.shop_owned(key, how)
  local lid = SELLS[key]
  if not (lid and A.shop_on() and A.ready()) then return 0 end
  local S = R.state
  if (S.ap_manual or {})[key] then return 0 end
  S.ap_shop = S.ap_shop or {}
  if S.ap_shop[lid] then return 0 end
  S.ap_shop[lid] = true
  A.owned_seen[lid] = nil
  A.owned_sent = A.owned_sent + 1
  R.mark_changed()
  local label = A.weapon_label(key)
  A.trace("shop check (owned)", lid, tostring(how))
  R.history(string.format("the %s is yours before Ms. Zurkon sold it (%s): her check is sent", label, tostring(how)))
  return 1
end

function A.owned_pass()
  local owns = RANDO_SHOP and RANDO_SHOP.owns
  if not (type(owns) == "function" and A.shop_on() and A.ready()) then return end
  local S = R.state
  for _, w in ipairs(A.VENDOR_WEAPONS) do
    local key, lid = "weapon:" .. w, "vendor:" .. w
    local ok, own, how = false, false, nil
    if not (S.ap_shop and S.ap_shop[lid]) and not (S.ap_manual or {})[key] then ok, own, how = pcall(owns, key) end
    if not (ok and own) then
      A.owned_seen[lid] = nil
    elseif not A.owned_seen[lid] then
      A.owned_seen[lid] = A.frames
    elseif A.frames - A.owned_seen[lid] >= A.OWNED_EVERY then
      if A.shop_owned(key, how) == 1 then
        R.say("Ms. Zurkon: you already have the " .. A.weapon_label(key) .. " - its check is sent",
              { type = "corner", duration = 5 })
      end
    end
  end
end

-- Her shop opening: the client lists the weapons not bought yet, on planets you can reach (A.vendor_lines), in its
-- window. Seen in the game (2026-12-12): opening her shop sends UIWeaponVendorStartEvent, UIWeaponVendorOpenEvent,
-- UIWeaponVendorTabEvent and UIWeaponVendorPurchaseTabOpenEvent, closing it UIWeaponVendorCloseEvent, all without
-- fields. Moving the cursor sends UIWeaponVendorMoveEvent, also without fields, so which weapon is selected is not
-- known; UIWeaponVendorVideoStartEvent (with WeaponName) never fired. HUD messages sent while her screen is open only
-- show once it closes, so the HUD is no use there.
function A.vendor_lines()
  local S, lines = R.state, {}
  for lid, e in pairs(A.shop_info) do
    local reachable = not e.planet or not S.access or S.access[e.planet] ~= nil
    if not (S.ap_shop and S.ap_shop[lid]) and reachable then lines[#lines + 1] = { lid = lid, e = e } end
  end
  table.sort(lines, function(a, b) return (a.e.n or 0) < (b.e.n or 0) end)
  for i, l in ipairs(lines) do
    local key = "weapon:" .. l.lid:sub(8)
    lines[i] = A.weapon_label(key) .. ": " .. l.e.text
  end
  return lines
end
function A.on_vendor_open()
  vendor_load = R.loads_seen or 0
  A.shop_opens = A.shop_opens + 1
  A.trace("shop open", A.shop_opens)
end

-- ------------------------------------------------------------------------------------------------------------
-- DeathLink (world 0.4.0, option death_link; the client tags its connection and talks to the server)
-- ------------------------------------------------------------------------------------------------------------
-- Your deaths: PlayerDeathEvent (seen in the game: one per death, sent by the hero), counted in A.dl.deaths for the
-- client (ap_status deaths=). Someone else's: the client asks ap_kill where the hero's HP is, sets it to 0 itself
-- (Lua cannot write memory: hero_health.py, WriteProcessMemory) and reports with ap_killed. The death that follows
-- is not counted, so it is not sent back.
-- Seen in the game (2026-12-12, 3.630.1.0 Epic): the hero's HeroHealth component (rivet.component gives its address,
-- which changes when the hero respawns, so it is asked for each time) holds his maximum HP at +0x80 and his current
-- HP at +0x88, both floats (200 and 200; a hit took the current one to 170). Writing 0 there killed Ratchet within
-- two seconds; he came back at 200. Events cannot do it: a DamageRequest of 1000000 queued to the hero arrived and was
-- ignored, and a real hit (an explosive crate) sent no damage events for the hero at all.
A.DEATHLINK_GRACE = 600          -- frames after a DeathLink kill whose death is not sent back (about 10 s)
A.RESPAWN_FRAMES = 600           -- frames after a death before a DeathLink kill is tried (the respawn)
A.HEALTH_COMPONENT = "HeroHealth"
A.HEALTH_MAX = 0x80              -- offsets of the floats in it
A.HEALTH_NOW = 0x88
A.dl = { deaths = 0, kills = 0, absorbed = 0, last_death = nil, grace_until = -1, error = nil }

function A.on_player_death()
  local d = A.dl
  d.last_death = A.frames
  if A.frames <= d.grace_until then
    d.absorbed = d.absorbed + 1
    A.trace("death from DeathLink: not sent back")
    return
  end
  d.deaths = d.deaths + 1
  A.trace("death", d.deaths)
end

-- where the hero's HeroHealth component is now (an address as hex text), or nil and why not
function A.hero_health()
  local hero = rivet.hero and rivet.hero()
  if not hero then return nil, "no hero" end
  if not rawget(rivet, "component") then return nil, "this rivet_hook cannot find components" end
  local ok, c = pcall(rivet.component, hero, A.HEALTH_COMPONENT)
  if not ok then return nil, tostring(c) end
  if type(c) ~= "table" or type(c.address) ~= "string" then return nil, "the hero has no " .. A.HEALTH_COMPONENT end
  return c.address
end

if R.subscribe then
  R.subscribe("WeaponLevelUpEvent", function(ev) A.saw("WeaponLevelUpEvent", ev.fields); A.on_weapon_level(ev.fields) end)
  R.subscribe("HeroLevelUpBeginEvent", function(ev) A.saw("HeroLevelUpBeginEvent", ev.fields); A.on_hero_level(ev.fields) end)
  -- Six more of rivet_hook's 64 event callbacks (RatchetRA v0.75 uses 54, the two above make 56, these 62).
  R.subscribe("PurchaseWeaponEvent", function(ev) A.saw("PurchaseWeaponEvent", ev.fields); A.on_purchase(ev.fields) end)
  R.subscribe("WeaponAddedEvent", function(ev)
    if A.shop_on() and A.ready() and not R.loading then
      local t = ev.fields and ev.fields.WeaponType
      A.weapon_added = {frame=A.frames, state=R.state, load=R.loads_seen, type=math.tointeger(t) or t}
    end
  end)
  R.subscribe("UIWeaponVendorOpenEvent", function(ev) A.saw("UIWeaponVendorOpenEvent", ev.fields); A.on_vendor_open() end)
  R.subscribe("UIWeaponVendorCloseEvent", function() vendor_load = nil end)
  R.subscribe("PlayerDeathEvent", function(ev) A.saw("PlayerDeathEvent", ev.fields); A.on_player_death() end)
  R.subscribe("GainRaritaniumEvent", function(ev) A.saw("GainRaritaniumEvent", ev.fields); A.on_raritanium(ev.fields) end)
end

-- a Progressive item arrives (A.deliver)
function A.receive_progressive(key, prefix, index, received)
  local w = "weapon:" .. key:sub(13)
  if not DB.items[w] then return false end
  local S = R.state
  S.ap_progressive = S.ap_progressive or {}
  S.ap_progressive[tostring(index)] = w
  local n, steps, label = A.copies(w), A.steps(w) or 1, A.weapon_label(w)
  local omega = "omega:" .. w:sub(8)
  local gave = false
  if n == 1 then
    R.grant(w, received ~= nil, prefix); gave = true
    A.shop_owned(w, "Archipelago item " .. index)
  end
  if n == steps and A.options.omega_weapons ~= false and DB.items[omega] then R.grant(omega, received ~= nil, prefix); gave = true end
  local cap = A.cap(w)
  R.history(string.format("Archipelago item %d: Progressive %s (%d of %d)", index, label, n, steps))
  if received then
    received("Progressive " .. label, cap and ("up to level " .. cap) or "max level unlocked")
  elseif not gave then
    R.say(prefix .. string.format("Progressive %s: up to level %s", label, cap and tostring(cap) or "max"),
          { type = "corner", duration = 4 })
  end
  -- levels the game already reported but the cap held back
  local st = A.wxp(w)
  local allowed = cap or A.WEAPON_LEVEL_MAX
  if (st.seen or 1) > st.level then
    A.record_levels("weaponlevel:" .. w:sub(8) .. ":", math.min(st.seen, allowed), label)
  end
  R.mark_changed()
  return true
end

-- every A.CAP_EVERY frames: each weapon at its cap is locked at the start of its level
function A.cap_pass()
  if not (A.progressive() and R.state and A.ready() and A.xp_access()) then return end
  local steps = (A.options or {}).progressive_steps
  if type(steps) ~= "table" then return end
  for _, w in ipairs(GEN.sorted_keys(steps)) do
    local cap = A.cap(w)
    if cap and A.copies(w) > 0 then
      local st = A.wxp(w)
      st.bank, st.held = nil, nil                  -- 0.4.1 kept XP in a bank: dropped
      if st.level >= cap then A.lock(w) end
    end
  end
end

function A.caps_state()
  if not A.progressive() then return "off" end
  if A.caps.error then return "error" end
  if not A.xp_access() then return "waiting" end
  return "on"
end

-- ------------------------------------------------------------------------------------------------------------
-- multipliers: the game's own LevelEconomyDataConfig, locked at the slot's values
-- ------------------------------------------------------------------------------------------------------------
A.ECONOMY = {
  bolt_multiplier = { "BoltMultiplier", "ChallengeBoltMultiplier" },
  raritanium_multiplier = { "RaritaniumMultiplier", "ChallengeRaritaniumMultiplier" },
  weapon_xp_multiplier = { "WpnXPMultiplier", "ChallengeWpnXPMultiplier" },
  hero_xp_multiplier = { "HeroXPMultiplier", "ChallengeHeroXPMultiplier" },
}
A.ECONOMY_CONFIG = "LevelEconomyDataConfig"
A.ECONOMY_EVERY = 120            -- frames between checks (about 2 s): a level load brings the authored values back
A.econ = { written = {}, configs = 0, writes = 0, error = nil }

function A.multiplier(option)
  local m = tonumber((A.options or {})[option])
  if not m or m ~= m or m <= 1 then return 1 end
  return math.min(m, 100)
end

function A.economy_wanted()
  for option in pairs(A.ECONOMY) do if A.multiplier(option) ~= 1 then return true end end
  return false
end

-- writes the multipliers into every loaded economy config that does not hold them; returns the number of writes
function A.apply_economy()
  if not (RANDO_SEED and RANDO_SEED.ap and A.economy_wanted()) then return 0 end
  if not (rivet.configs and rivet.config and rivet.config_set) then
    A.econ.error = "this rivet_hook has no config functions"
    return 0
  end
  local ok, list = pcall(rivet.configs, A.ECONOMY_CONFIG)
  if not ok or type(list) ~= "table" then
    A.econ.error = "rivet.configs: " .. tostring(list)
    return 0
  end
  local writes, seen = 0, 0
  for _, c in ipairs(list) do
    local okc, cfg = pcall(rivet.config, c.id)
    if okc and type(cfg) == "table" then
      seen = seen + 1
      local mine = A.econ.written[c.id] or {}
      A.econ.written[c.id] = mine
      for option, fields in pairs(A.ECONOMY) do
        local m = A.multiplier(option)
        for _, field in ipairs(fields) do
          local current = tonumber(cfg[field])
          local done = mine[field]
          -- first sight, or the config was loaded again with its authored value: multiply that value
          if current and m ~= 1 and not (done and math.abs(current - done.value) < 1e-4) then
            local base = current > 0 and current or 1.0
            local value = base * m
            local okw, err = pcall(rivet.config_set, c.id, field, value)
            if okw then
              mine[field] = { base = base, value = value }
              writes = writes + 1
              A.trace("multiplier", c.id, field, current, "->", value)
            else
              A.econ.error = "rivet.config_set " .. field .. ": " .. tostring(err)
            end
          end
        end
      end
    end
  end
  A.econ.configs = seen
  if writes > 0 then
    A.econ.writes = A.econ.writes + writes
    A.econ.error = nil
    log(string.format("multipliers written to %d field(s) of %d %s", writes, seen, A.ECONOMY_CONFIG))
  end
  return writes
end

function A.economy_state()
  if not A.economy_wanted() then return "off" end
  if A.econ.error then return "error" end
  if A.econ.configs == 0 then return "waiting" end
  return "on"
end

-- level-ups seen before the save was restored, capped weapons (every A.CAP_EVERY frames) and the multipliers
-- (every A.ECONOMY_EVERY frames)
A.frames = 0
-- ------------------------------------------------------------------------------------------------------------
-- planet shuffle (0.4.1, locked on in 0.4.2). The world's logic is RatchetRA's planet shuffle: planets open with
-- their Coordinates, which come from the multiworld, from Nefarious City as the hub. That is the core loop, so for an
-- Archipelago seed it is always on. RatchetRA keeps it OFF until the player presses its 0 key; the bridge switches it
-- on through RatchetRA's own switch (RANDO_HUB.set_shuffle) whenever it finds it off (a fresh save, a restore of an
-- old one), and refuses to switch it off (the 0 key says so in the game). Before the parade of a New Game, the hub
-- starts when the parade ends; in a run already past the parade, with the next New Game (RatchetRA never moves a run
-- in progress).
-- ------------------------------------------------------------------------------------------------------------
A.shuffle_note = nil
A.SHUFFLE_REFUSED = "Archipelago: planet shuffle stays on"
function A.lock_shuffle()
  local H = RANDO_HUB
  if not (H and H.set_shuffle) or H.ap_locked == H.set_shuffle then return end
  local set_shuffle = H.set_shuffle
  H.set_shuffle = function(on, why, ...)
    if not on and A.ready() then
      log("planet shuffle OFF refused (" .. tostring(why) .. "): planets open with Coordinates from the multiworld")
      R.say(A.SHUFFLE_REFUSED, { type = "center", sub = "your Coordinates come from the multiworld", duration = 5 })
      return false
    end
    return set_shuffle(on, why, ...)
  end
  H.ap_locked = H.set_shuffle
end
function A.shuffle_pass()
  local S = R.state
  if not (A.ready() and S) then return end
  local H = RANDO_HUB
  if not (H and H.set_shuffle and H.shuffle_off) then
    if not S.ap_shuffle_set then
      S.ap_shuffle_set = true
      A.shuffle_note = "15_rando_hub.lua is not loaded: the game's own story order is played"
      log("RANDO-ERROR planet shuffle: " .. A.shuffle_note)
    end
    return
  end
  A.lock_shuffle()
  if not H.shuffle_off() then
    if not S.ap_shuffle_set then S.ap_shuffle_set = true; R.mark_changed(); A.shuffle_note = A.shuffle_note or "already on" end
    return
  end
  S.ap_shuffle_set = true
  R.mark_changed()
  local ok, err = pcall(H.set_shuffle, true, "Archipelago")
  A.shuffle_note = ok and "switched on" or ("could not switch it on: " .. tostring(err))
  A.trace("planet shuffle", A.shuffle_note)
end
-- a planet opens with its Coordinates (0.4.2). RatchetRA's hub also keeps a visit closed until you hold the items it
-- requires (the Hoverboots, for Torren IV and Ardolis), so nobody lands somewhere they can't finish. In an
-- Archipelago seed the logic already sees to that (nothing anyone needs is there before its items), so the hub here
-- only keeps the story's own order: the visits a visit follows, and the story abilities (Phantom Dash, the Hurlshot)
-- other visits hand out. Everything that asks whether a visit is open goes through C.hub_playable.
do
  local C = RANDO_CAMPAIGN
  if C and C.hub_playable and not C.ap_open then
    local hub_playable = C.hub_playable
    function C.hub_playable(d, done, access, has, abilities, all_ids, ...)
      if RANDO_SEED and RANDO_SEED.ap then
        return hub_playable(d, done, access, function() return true end, abilities, all_ids, ...)
      end
      return hub_playable(d, done, access, has, abilities, all_ids, ...)
    end
    C.ap_open = C.hub_playable
  end
end

function A.shuffle_state()
  if not (R.planet_shuffle_on) then return "unknown" end
  if not R.planet_shuffle_on() then return "off" end
  return (R.hub_active and R.hub_active()) and "on" or "waiting"
end
-- a New Game starts a fresh state: ap_shuffle_set stays (RatchetRA keeps planet_shuffle itself)
local reset_for_new_game = R.reset_for_new_game
if reset_for_new_game then
  function R.reset_for_new_game(...)
    local set = R.state and R.state.ap_shuffle_set
    local result = reset_for_new_game(...)
    if R.state and set then R.state.ap_shuffle_set = set end
    return result
  end
end

-- ------------------------------------------------------------------------------------------------------------
-- story objectives seen (0.4.1), for future objective checks. Story checks are two per planet (RatchetRA's model),
-- and the game's objective names are only known from play: every objective the game reports done
-- (ObjectiveStateChangedEvent, ObjectiveState 2) is recorded in R.state.ap_objectives["<mission>/<objective>"] = its
-- order, saved with RatchetRA's state, and listed by ap_objectives (the client adds them to /report). No event slot of
-- its own: RatchetRA's R.on_objective, which its own subscription calls, is wrapped.
-- ------------------------------------------------------------------------------------------------------------
A.OBJECTIVES_MAX = 3000
A.OBJECTIVE_DONE = 2
function A.note_objective(mission, objective, state)
  local S = R.state
  if not (RANDO_SEED and RANDO_SEED.ap and S) or tonumber(state) ~= A.OBJECTIVE_DONE then return end
  if type(mission) ~= "string" or type(objective) ~= "string" or mission == "" or objective == "" then return end
  S.ap_objectives = S.ap_objectives or {}
  S.ap_objectives_n = S.ap_objectives_n or 0
  local key = mission .. "/" .. objective
  if S.ap_objectives[key] or S.ap_objectives_n >= A.OBJECTIVES_MAX then return end
  S.ap_objectives_n = S.ap_objectives_n + 1
  S.ap_objectives[key] = S.ap_objectives_n
  R.mark_changed()
end
local on_objective = R.on_objective
if on_objective then
  function R.on_objective(mission, objective, state, ...)
    pcall(A.note_objective, mission, objective, state)
    return on_objective(mission, objective, state, ...)
  end
end

function A.tick()
  pcall(A.shuffle_pass)
  if A.ready() and #A.early_events > 0 then
    local early = A.early_events
    A.early_events = {}
    for _, e in ipairs(early) do
      if e[1] == "weapon" then A.on_weapon_level(e[2])
      elseif e[1] == "shop" then A.on_purchase(e[2])
      elseif e[1] == "raritanium" then A.on_raritanium(e[2])
      else A.on_hero_level(e[2]) end
    end
  end
  local ok, err = pcall(A.cap_pass)
  if not ok then A.caps.error = tostring(err) end
  if A.frames % A.OWNED_EVERY == 0 then pcall(A.owned_pass) end
  if A.frames % A.ECONOMY_EVERY == 0 then
    ok, err = pcall(A.apply_economy)
    if not ok then A.econ.error = tostring(err) end
  end
end
pcall(rivet.on_frame, function()
  A.frames = A.frames + 1
  if notices[1] then pcall(show_notice) end
  if A.purchases[1] then handle_purchase() end
  if A.frames % 5 == 0 then
    local ok, err = pcall(A.refresh_shop_locks)
    if not ok then A.lock_error = err end
  end
  if A.frames % A.CAP_EVERY == 0 then A.tick() end
end)

-- ------------------------------------------------------------------------------------------------------------
-- the client's calls
-- ------------------------------------------------------------------------------------------------------------
-- Local softlock recovery. A snapshot describes RatchetRA's saved flags and
-- delivery observations. It cannot enumerate the game's native inventory.
do
  local fixed = {corson_v=true, nefarious_city=true, scarstu=true}
  local gadgets = {glitch=true, box_breaker=true, omniglove=true, hoverboots=true, map_o_matic=true}
  local function supported(key, it)
    return it and (it.category == "coordinates" or gadgets[key]
        or (it.category == "weapon" and (it.acquisition == "pool" or it.acquisition == "reward")))
  end
  local function observed(s, key, it)
    if it.category == "coordinates" then return s.access[it.planet] and "open" or "absent" end
    local w = key:match("^weapon:(.+)")
    if w and ((s.omega or {})[w] or s.inventory["omega:" .. w]) then return "omega" end
    local status = ((s.real or {})[key] or {}).status
    local held = RANDO_OMEGA and RANDO_OMEGA.held
    if w and type(held) == "table" and held[w] and status ~= "sent" then return "observed" end
    if status == "queued" or status == "sent" then return status end
    if (s.gadgets_seen or {})[key] or (it.type_id and RANDO_REAL.seen[it.type_id]) then return "observed" end
    if status then return status end
    if s.inventory[key] or (w and s.weapons[w]) or (s.gadgets or {})[key] then return "tracked" end
    return "absent"
  end
  local function ready()
    if A.state_name() ~= "ready" or not R.restored then return "wait for your save to load" end
    if R.loading or not rivet.scene_ready() or not rivet.hero() or rivet.hero() == 0 then return "wait for gameplay" end
    if vendor_load == (R.loads_seen or 0) then return "close the shop" end
    if A.purchases[1] then return "wait for the previous transaction" end
  end
  local function blocked(action, key)
    local s, it = R.state, DB.items[key]
    if not supported(key, it) or (action ~= "add" and action ~= "remove") then return "unsupported repair" end
    local state = observed(s, key, it)
    if state == "omega" then return "an Omega upgrade depends on this weapon" end
    if action == "add" and state ~= "absent" and state ~= "failed" and state ~= "tracked" then
      return "already recorded or pending (" .. state .. ")"
    end
    if it.category == "coordinates" then
      if action == "remove" then
        if fixed[it.planet] then return "protected starting coordinates" end
        if not s.current_planet then return "wait until the current planet is known" end
        if s.current_planet == it.planet then return "travel away from this planet first" end
        if state == "absent" then return "coordinates already absent" end
      end
      return
    end
    local g = RANDO_REAL
    if not g or not g.enabled or not DB.real_items[key] or (it.category == "weapon" and not g.weapons) then
      return "real delivery unavailable"
    end
    local delivery = ((s.real or {})[key] or {}).status
    if (g.busy and g.busy.item == key) or delivery == "sent" or delivery == "queued" then
      return "delivery in progress"
    end
    if action == "remove" then
      local addr = A.shop_channel()
      if not addr or g.u32_at(addr + SHOP_MB.repair) ~= APR1 then return "install the APR1 helper and restart" end
      if g.u32_at(addr + SHOP_MB.req) ~= g.u32_at(addr + SHOP_MB.done) then return "helper busy" end
    end
  end
  function ap_repair_state(action, key)
    local why = ready()
    if why then return "error|" .. why end
    if action then
      why = blocked(action, key)
      if why then return "error|" .. why end
    end
    local s, rows = R.state, {}
    for k,it in pairs(DB.items) do
      if supported(k, it) then
        local value = observed(s, k, it)
        if (s.ap_manual or {})[k] == true then value = value .. "*" end
        rows[#rows+1] = k .. "=" .. value
      end
    end
    table.sort(rows)
    return table.concat({RANDO_SEED.seed, RANDO_SEED.fingerprint, R.boot, s.run or 0, s.ap_received or 0,
        R.loads_seen or 0, rivet.hero(), s.current_planet or "-", table.concat(rows, ";")}, "|")
  end
  function A.finish_repair(job, err)
    local s, key, g = job.state, job.key, RANDO_REAL
    if not err and (R.loads_seen ~= job.load or R.loading or rivet.hero() ~= job.hero) then err = "scene changed" end
    if err then
      A.repair_result = "uncertain " .. key .. " " .. tostring(err):gsub("[;=\r\n]", " "):sub(1,100)
      return
    end
    local it = DB.items[key]
    if it.category == "weapon" then
      s.weapons[key:sub(8)] = nil
      for t, item in pairs(s.weapon_types or {}) do
        if item == key and g.wseen then g.wseen[t] = nil end
      end
      clear_purchase(s, key)
      s.ap_removed = s.ap_removed or {}
      s.ap_removed[key] = true
    else
      if s.gadgets then s.gadgets[key] = nil end
      if s.gadgets_seen then s.gadgets_seen[key] = nil end
      if it.type_id then g.seen[it.type_id] = nil end
    end
    s.inventory[key] = nil
    if s.real then s.real[key] = nil end
    -- The held-weapon scan can lag behind the helper. A stale observation
    -- must not grant a vendor location after a manual removal.
    s.ap_manual = s.ap_manual or {}
    s.ap_manual[key] = it.category == "weapon" and "removed" or nil
    A.repair_result = "removal dispatched for " .. key .. ". Verify in game."
    R.history("local repair: " .. A.repair_result)
    R.mark_changed()
  end
  function ap_repair_apply(action, key, preview, version, manual)
    if action ~= "add" and action ~= "remove" then return "unsupported repair" end
    if type(preview) ~= "string" or preview:sub(1,6) == "error|" or preview ~= ap_repair_state(action, key)
        or version ~= R.version then return "cancelled - state changed, preview again" end
    local s, it = R.state, DB.items[key]
    if it.category == "coordinates" then
      -- Do not pay banked locations, simulate a mission or force a flight.
      s.access[it.planet] = action == "add" or nil
      if action == "add" and RANDO_HUB and RANDO_HUB.on_access then pcall(RANDO_HUB.on_access, it.planet) end
      A.repair_result = action .. " " .. key .. " applied to the local travel list"
    elseif action == "add" then
      local old = (s.real or {})[key]
      if old and old.status == "failed" then s.real[key] = nil end
      local result = RANDO_REAL.request(key)
      if result ~= "queued" and result ~= "done" then
        if old then s.real[key] = old end
        return "grant refused by RatchetRA"
      end
      s.inventory[key] = true
      if it.category == "weapon" then s.weapons[key:sub(8)] = true end
      A.repair_result = "grant " .. result .. " for " .. key .. ". Verify in game."
    else
      A.repair_result = "pending removal of " .. key
      A.purchases[1] = {manual=true, state=s, key=key, load=R.loads_seen, hero=rivet.hero()}
      handle_purchase()
      return A.repair_result
    end
    s.ap_manual = s.ap_manual or {}
    s.ap_manual[key] = nil
    if action == "add" then
      if manual then s.ap_manual[key] = true
      elseif it.category == "weapon" then s.ap_manual[key] = "restored" end
    end
    R.history("local repair: " .. A.repair_result)
    return A.repair_result
  end
end

local function count(t) local n = 0; for _ in pairs(t or {}) do n = n + 1 end; return n end

function A.state_name()
  if RANDO_SEED and not RANDO_SEED.ap then return "wrong_seed" end
  if RANDO_SEED and A.seed_text and RANDO_SEED.seed ~= A.seed_text then return "wrong_seed" end
  if not RANDO_SEED then
    if A.gen_error then return "failed" end
    if not A.seed_text then return "waiting" end
    return "generating"
  end
  if not A.ready() then return "restoring" end
  return "ready"
end

-- protocol=2;bridge=..;kit=..;release=..;state=..;seed=..;received=..;checked=..;complete=0|1;bolts=..;
-- restored=0|1;run=..;econ=off|waiting|on|error;caps=off|waiting|on|error;levels=..;debug=on|off;
-- shop=..;shop_owned=..;shop_info=..;shop_opens=..;deaths=..;raritanium=..;shuffle=off|waiting|on|unknown[;error=..][;econ_error=..][;caps_error=..]
function ap_status()
  local S = R.state
  local fields = {
    "protocol=" .. A.PROTOCOL,
    "bridge=" .. A.VERSION,
    "kit=" .. tostring(R.KIT_VERSION),
    "release=" .. tostring(R.RELEASE),
    "state=" .. A.state_name(),
    "seed=" .. tostring(RANDO_SEED and RANDO_SEED.seed or ""),
    "received=" .. tostring(S and S.ap_received or 0),
    "checked=" .. tostring(S and (count(S.collected) + count(S.ap_levels) + count(S.ap_shop)) or 0),
    "complete=" .. ((S and S.campaign_complete) and "1" or "0"),
    "bolts=" .. tostring(S and R.bolts_collected() or 0),
    "restored=" .. (R.restored and "1" or "0"),
    "run=" .. tostring(S and S.run or 0),
    "econ=" .. A.economy_state(),
    "caps=" .. A.caps_state(),
    "levels=" .. tostring(S and count(S.ap_levels) or 0),
    "debug=" .. (A.debug and "on" or "off"),
    "shop=" .. tostring(S and count(S.ap_shop) or 0),
    "shop_owned=" .. tostring(A.owned_sent),
    "shop_helper=" .. (A.shop_channel() and "ready" or "missing"),
    "repairs=1",
    "repair=" .. (A.repair_result or ""),
    "shop_sent=" .. tostring(A.shop_sent),
    "shop_pending=" .. tostring(#A.purchases),
    "shop_locked=" .. A.locked_names(),
    "shop_info=" .. tostring(count(A.shop_info)),
    "shop_opens=" .. tostring(A.shop_opens),
    "deaths=" .. tostring(A.dl.deaths),
    "raritanium=" .. tostring(S and S.ap_raritanium or 0),
    "shuffle=" .. A.shuffle_state(),
  }
  if A.gen_error then fields[#fields + 1] = "error=" .. A.gen_error:gsub("[;=]", ",") end
  if A.shop_error then fields[#fields + 1] = "shop_error=" .. A.shop_error end
  if A.lock_error then fields[#fields+1] = "lock_error=" .. tostring(A.lock_error):gsub("[;=\r\n]"," "):sub(1,120) end
  if A.econ.error then fields[#fields + 1] = "econ_error=" .. A.econ.error:gsub("[;=]", ",") end
  if A.caps.error then fields[#fields + 1] = "caps_error=" .. A.caps.error:gsub("[;=]", ",") end
  return table.concat(fields, ";")
end

-- the client names the seed of its slot and passes the slot's options (a table)
function ap_set_seed(text, options)
  if type(text) ~= "string" or text:sub(1, 3) ~= "ap-" then return "bad seed" end
  if type(options) == "table" then A.options = options end
  A.trace("seed", text, type(options) == "table" and "with options" or "without options")
  A.apply_shop_settings()
  if RANDO_SEED then
    A.seed_text = text
    pcall(A.apply_economy)
    return A.state_name()
  end
  if A.seed_text ~= text then
    A.seed_text = text
    A.gen_error = nil
    log("Archipelago seed " .. text)
  end
  use_seed(text)
  -- restored_weapons = "auto": RatchetRA waits for its companion to say whether ARSENAL_RESTORED is installed. The
  -- slot already decided whether its weapons are in the pool, so that answers it.
  if R.arsenal_pending and R.resolve_arsenal then
    R.resolve_arsenal(A.options.arsenal_restored_weapons == true, "the Archipelago slot's arsenal_restored_weapons option")
  end
  return A.state_name()
end

-- the locations checked so far: "<total>|key,key,..." (a page of up to 150 keys, sorted)
A.PAGE = 150
function ap_checks(page)
  local S = R.state
  if not (RANDO_SEED and RANDO_SEED.ap and S) then return "0|" end
  local keys = {}
  for lid in pairs(S.collected) do keys[#keys + 1] = lid end
  for lid in pairs(S.ap_levels or {}) do keys[#keys + 1] = lid end
  for lid in pairs(S.ap_shop or {}) do keys[#keys + 1] = lid end
  table.sort(keys)
  page = math.max(1, math.tointeger(page) or 1)
  local out = {}
  for i = (page - 1) * A.PAGE + 1, math.min(#keys, page * A.PAGE) do out[#out + 1] = keys[i] end
  return tostring(#keys) .. "|" .. table.concat(out, ",")
end

-- the story objectives seen done, in the order they were: "<total>|mission/objective,..." (a page of
-- A.OBJECTIVES_PAGE: the pipe's answers stop at 4095 characters, and these names run to about 60)
A.OBJECTIVES_PAGE = 50
function ap_objectives(page)
  local S = R.state
  local keys = {}
  for key in pairs(S and S.ap_objectives or {}) do keys[#keys + 1] = key end
  table.sort(keys, function(a, b) return S.ap_objectives[a] < S.ap_objectives[b] end)
  page = math.max(1, math.tointeger(page) or 1)
  local out = {}
  for i = (page - 1) * A.OBJECTIVES_PAGE + 1, math.min(#keys, page * A.OBJECTIVES_PAGE) do out[#out + 1] = keys[i] end
  return tostring(#keys) .. "|" .. table.concat(out, ",")
end

-- items: list[i] = { key, sender, optional AP name } is the server's item number first + i - 1 (counting from 1). Items already
-- given are skipped; a gap stops the list. Returns how many items have been given in total.
function ap_receive(first, list)
  local S = R.state
  -- A same-slot reward can arrive before the next game frame. Finish the
  -- purchase before accepting it so the real delivery is never taken away.
  if A.state_name() ~= "ready" or A.purchases[1] then return "wait" end
  S.ap_received = S.ap_received or 0
  first = math.tointeger(first) or 1
  for i, entry in ipairs(list or {}) do
    local index = first + i - 1
    if index == S.ap_received + 1 then
      A.deliver(entry[1], entry[2], index, entry[3])
      S.ap_received = index
      R.mark_changed()
    elseif index > S.ap_received + 1 then
      break
    end
  end
  return tostring(S.ap_received)
end

-- a message on the HUD (items sent to other players, hints, ...)
function ap_say(text, kind)
  if type(text) ~= "string" or text == "" then return "empty" end
  if kind then R.say(text, { type = kind, duration = 4 }) else item_notice(text) end
  return "ok"
end

-- someone else's DeathLink: "ok" (the hero was sent his death), or "wait:<why>" (the client tries again)
-- someone else's DeathLink, step 1: "hp:<HeroHealth address>:<max HP offset>:<current HP offset>" for the client to
-- write 0 to, or "wait:<why>" (the client asks again). The grace starts now, before the write: the death it causes
-- may come before ap_killed.
function ap_kill(source)
  if not A.ready() then return "wait:not ready" end
  local d = A.dl
  if d.last_death and A.frames - d.last_death < A.RESPAWN_FRAMES then return "wait:respawning" end
  local address, err = A.hero_health()
  if not address then
    d.error = err
    return "wait:" .. tostring(err)
  end
  d.error = nil
  d.grace_until = A.frames + A.DEATHLINK_GRACE
  A.trace("DeathLink from", tostring(source), "HeroHealth at", address)
  return string.format("hp:%s:%d:%d", address, A.HEALTH_MAX, A.HEALTH_NOW)
end

-- step 2: the client set the hero's HP to 0
function ap_killed(source)
  local d = A.dl
  d.kills = d.kills + 1
  d.grace_until = A.frames + A.DEATHLINK_GRACE
  R.history("DeathLink from " .. tostring(source))
  R.say("DeathLink: " .. tostring(source or "someone") .. " died", { type = "corner", duration = 4 })
  return "ok"
end

-- what buying each of Ms. Zurkon's weapons sends, in the order her lines go:
-- list[i] = { "vendor:enforcer", "sends Hookshot to Alice", "corson_v" (the planet whose visit opens it) }
function ap_shop_info(list, checked)
  -- A reconnect can restore the server's checks before the local save catches
  -- up. Mark those rows without generating a purchase or touching inventory.
  if type(checked) == "table" and A.shop_on() and A.state_name() == "ready" then
    local s = R.state
    s.ap_shop = s.ap_shop or {}
    for _, lid in ipairs(checked) do
      local w = type(lid) == "string" and lid:match("^vendor:(.+)$")
      if w and SELLS["weapon:" .. w] == lid and not s.ap_shop[lid] then
        s.ap_shop[lid] = true
        R.mark_changed()
      end
    end
  end
  local info = {}
  for i, e in ipairs(list or {}) do
    if type(e) == "table" and type(e[1]) == "string" and e[2] ~= nil then
      info[e[1]] = { text = tostring(e[2]), planet = e[3], n = i }
    end
  end
  A.shop_info = info
  return tostring(count(info))
end

-- what buying each of her weapons still for sale sends, one line each ("Enforcer: sends Hookshot to Alice")
function ap_shop_lines()
  if not (A.shop_on() and A.ready()) then return "" end
  return table.concat(A.vendor_lines(), "\n")
end

-- start without the companion: RatchetRA's progress is then NOT saved between game sessions
function ap_start_unsaved()
  if not (RANDO_SEED and RANDO_SEED.ap) then return "no seed" end
  if R.restored then return "already started" end
  return tostring(rando_mark_restored())
end

-- ------------------------------------------------------------------------------------------------------------
-- playtest diagnostics
-- ------------------------------------------------------------------------------------------------------------
-- ap_debug("on" | "off"): every action of the bridge goes to rivet.log as it happens. Returns "on" or "off".
function ap_debug(on)
  A.debug = (on == true or on == "on" or on == 1)
  log("debug trace " .. (A.debug and "on" or "off"))
  return A.debug and "on" or "off"
end

local function yes(v) return v and "yes" or "no" end
local function sorted(t)
  local keys = {}
  for k in pairs(t or {}) do keys[#keys + 1] = k end
  table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
  return keys
end

-- everything a playtest needs to say what worked: one line per finding, sections that fail say why
function ap_report()
  local S = R.state
  local lines = {}
  local function add(fmt, ...) lines[#lines + 1] = select("#", ...) > 0 and string.format(fmt, ...) or fmt end
  local function section(title, fn)
    add("")
    add("== " .. title)
    local ok, err = pcall(fn)
    if not ok then add("  (this section failed: %s)", tostring(err)) end
  end

  add("APRiftApart bridge %s (protocol %d), RatchetRA %s (kit %s; written for kit %s)", A.VERSION, A.PROTOCOL,
      tostring(R.RELEASE), tostring(R.KIT_VERSION), A.WRITTEN_FOR_KIT)
  add("state %s, seed %s, frames %d, debug trace %s", A.state_name(), tostring(RANDO_SEED and RANDO_SEED.seed or "-"),
      A.frames, A.debug and "on" or "off")

  section("rivet_hook", function()
    local fns = {}
    for _, name in ipairs({ "on_event", "on_frame", "configs", "config", "config_set", "read", "write", "notify" }) do
      fns[#fns + 1] = name .. " " .. yes(rawget(rivet, name) ~= nil)
    end
    add("  functions: %s", table.concat(fns, ", "))
  end)

  section("planet shuffle", function()
    add("  %s (bridge: %s); hub started %s, visits done %s", A.shuffle_state(), tostring(A.shuffle_note or "not set yet"),
        yes(R.hub_active and R.hub_active()), tostring(S and S.hub and S.hub.n_done or 0))
  end)

  section("save", function()
    add("  RatchetRA state %s, started %s, restored %s, run %s", yes(S), yes(S and S.started), yes(R.restored),
        tostring(S and S.run or 0))
    if S then
      local levels = 0
      for _ in pairs(S.ap_levels or {}) do levels = levels + 1 end
      local collected = 0
      for _ in pairs(S.collected or {}) do collected = collected + 1 end
      local bought = 0
      for _ in pairs(S.ap_shop or {}) do bought = bought + 1 end
      add("  checked %d RatchetRA locations, %d level-ups and %d purchases; items given %d; Gold Bolts %d", collected,
          levels, bought, S.ap_received or 0, R.bolts_collected())
      add("  AP notices waiting %d, currency payouts pending %d", #notices, #(S.currency_queue or {}))
      local addr = A.shop_channel()
      add("  repair helper %s, last repair %s",
          addr and RANDO_REAL.u32_at(addr + SHOP_MB.repair) == APR1 and "ready" or "missing", A.repair_result or "none")
      for _, entry in ipairs(S.currency_queue or {}) do
        add("  pending %s x%s (%s)", tostring(entry.item), tostring(entry.count), tostring(entry.why))
      end
    end
    if A.gen_error then add("  seed error: %s", A.gen_error) end
    if A.shop_on() then
      add("  shop helper %s, %d pending, %d removals dispatched", A.shop_channel() and "ready" or "missing",
          #A.purchases, A.shop_sent)
      if A.shop_error then add("  last shop problem: %s", A.shop_error) end
      add("  locked vendor rows: %s", A.locked_names())
      if A.lock_error then add("  vendor lock problem: %s", A.lock_error) end
    end
  end)

  section("options from the client", function()
    local o = A.options or {}
    local parts = {}
    for _, k in ipairs(sorted(o)) do
      local v = o[k]
      if type(v) == "table" then
        local n = 0
        for _ in pairs(v) do n = n + 1 end
        v = "{" .. n .. " entries}"
      end
      parts[#parts + 1] = tostring(k) .. "=" .. tostring(v)
    end
    add("  %s", #parts > 0 and table.concat(parts, ", ") or "none yet")
  end)

  section("game events", function()
    for _, class in ipairs({ "WeaponLevelUpEvent", "HeroLevelUpBeginEvent", "PurchaseWeaponEvent",
                             "UIWeaponVendorOpenEvent", "PlayerDeathEvent" }) do
      local e = A.seen[class]
      add("  %s: %d seen%s", class, e and e.count or 0, e and (" (last: " .. e.last .. ")") or "")
    end
    add("  waiting for the save to be restored: %d", #A.early_events)
  end)

  section("multipliers", function()
    add("  state %s, wanted %s, configs seen %d, writes %d%s", A.economy_state(), yes(A.economy_wanted()),
        A.econ.configs, A.econ.writes, A.econ.error and (", error: " .. A.econ.error) or "")
    if rivet.configs and rivet.config then
      local ok, list = pcall(rivet.configs, A.ECONOMY_CONFIG)
      for _, c in ipairs(ok and type(list) == "table" and list or {}) do
        local okc, cfg = pcall(rivet.config, c.id)
        local parts = {}
        for _, option in ipairs(sorted(A.ECONOMY)) do
          for _, field in ipairs(A.ECONOMY[option]) do
            local done = A.econ.written[c.id] and A.econ.written[c.id][field]
            parts[#parts + 1] = string.format("%s=%s%s", field, okc and type(cfg) == "table" and tostring(cfg[field]) or "?",
                                              done and string.format(" (authored %s)", tostring(done.base)) or "")
          end
        end
        add("  %s: %s", tostring(c.id), table.concat(parts, ", "))
      end
    end
  end)

  section("weapons", function()
    local O, why = A.xp_access()
    add("  weapon records: %s", O and "found" or tostring(why))
    if O then
      local held = {}
      for _, w in ipairs(sorted(O.inv.records)) do
        local okh, h = pcall(O.xp_holder, w)
        if okh and h then held[#held + 1] = string.format("%s %d XP%s", w, h.xp, h.omega and " (Omega)" or "") end
      end
      add("  held: %s", #held > 0 and table.concat(held, ", ") or "none found")
    end
    local pending, done = 0, 0
    for lid in pairs(S and S.xp_pending or {}) do if tostring(lid):sub(1, 3) == "ap:" then pending = pending + 1 end end
    for lid in pairs(S and S.xp_done or {}) do if tostring(lid):sub(1, 3) == "ap:" then done = done + 1 end end
    add("  weapon XP items: %d waiting, %d given", pending, done)
    add("  level caps: %s, XP writes %d%s", A.caps_state(), A.caps.writes, A.caps.error and (", error: " .. A.caps.error) or "")
    if A.progressive() and S then
      for _, w in ipairs(sorted(S.ap_wxp)) do
        local st = S.ap_wxp[w]
        add("  %s: copies %d of %s, cap %s, level %d, floor %d, seen %s", w, A.copies(w),
            tostring(A.steps(w)), tostring(A.cap(w) or "none"), st.level or 1, st.floor or 0,
            tostring(st.seen or "-"))
      end
    end
  end)

  section("Raritanium checks", function()
    local limit = tonumber((A.options or {}).raritanium_checks) or 0
    local given = {}
    for _, g in ipairs(A.rari_given) do given[#given + 1] = tostring(g.amount) end
    add("  collected %d (Archipelago's not counted); checks every %d up to %d; Archipelago's still to come: %s",
        S and S.ap_raritanium or 0, A.RARITANIUM_STEP, limit, #given > 0 and table.concat(given, ", ") or "none")
  end)

  section("shop checks and DeathLink", function()
    add("  shop checks %s, shop_close_slots %s; bought %s; known for her weapons: %d", A.shop_on() and "on" or "off",
        tostring(R.config and R.config.shop_close_slots), #sorted(S and S.ap_shop) > 0 and
        table.concat(sorted(S and S.ap_shop), ", ") or "none", count(A.shop_info))
    local owned = {}
    for lid, frame in pairs(A.owned_seen) do owned[#owned + 1] = lid .. " (frame " .. frame .. ")" end
    table.sort(owned)
    add("  sent because the weapon was already yours, this session: %d; read as yours, waiting: %s", A.owned_sent,
        #owned > 0 and table.concat(owned, ", ") or "none")
    local d = A.dl
    add("  deaths %d; DeathLink kills %d, deaths that followed them %d%s", d.deaths, d.kills, d.absorbed,
        d.error and (", last refusal: " .. d.error) or "")
  end)

  section("last actions (oldest first)", function()
    if #A.notes == 0 then add("  none yet") end
    for _, line in ipairs(A.notes) do add("  " .. line) end
  end)
  return table.concat(lines, "\n")
end

log("Archipelago bridge " .. A.VERSION .. " loaded (RatchetRA " .. tostring(R.RELEASE) .. ", kit " .. tostring(R.KIT_VERSION) .. ")")
