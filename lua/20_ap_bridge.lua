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
--     ("weaponlevel:enforcer:3", "herolevel:4"), kept in RatchetRA's state next to the locations it checks.
--   * 0.2.0: progressive weapons. "progressive:<weapon>" items: the first gives the weapon, each further one lets
--     it reach one more level, the last lifts the cap (and gives its Omega upgrade). See "progressive weapons" below.
--   * 0.2.0: multipliers. The game's LevelEconomyDataConfig holds its Bolts, Raritanium, weapon XP and hero XP
--     multipliers (normal and Challenge Mode). The slot's multipliers are written over the authored values with
--     rivet.config_set, again whenever a level load brings the config back with its authored values.
--
-- The client talks to this file through rivet_hook's pipe bridge ([bridge] enabled = true in rivet.toml) with
-- script.exec. Every function the client calls starts with ap_ and returns a string.

AP_BRIDGE = AP_BRIDGE or {}
local A = AP_BRIDGE
A.VERSION = "0.2.0"
A.PROTOCOL = 2
A.WRITTEN_FOR_KIT = "10.0.39"       -- RatchetRA v0.75

local function log(...) pcall(rivet.log, "[ap]", ...) end
A.log = log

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
    shop = "shuffle",
    shop_weapons = 0,                   -- every weapon is an Archipelago item: Ms. Zurkon's weapon slots are closed
    shop_bonus = false,
    weapon_xp = false,
    start_omega = 0,
    omega_early = false,
    exclude = "",
  }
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

function A.deliver(key, from, index)
  local prefix = (type(from) == "string" and from ~= "") and ("From " .. from .. ": ") or "Archipelago: "
  local kind, amount = GEN.parse_filler(key)
  if kind then
    local cur = DB.filler and DB.filler[kind] and DB.filler[kind].item
    local ok = cur and RANDO_REAL and RANDO_REAL.give_currency and RANDO_REAL.give_currency(cur, amount, "ap:" .. index)
    local label = (cur and DB.items[cur] and DB.items[cur].name) or kind
    R.history(string.format("Archipelago item %d: %d %s%s", index, amount, label, ok and "" or " (not given: real items are off)"))
    R.say(prefix .. string.format("%d %s", amount, label), { type = "corner", duration = 3 })
    return true
  end
  if type(key) == "string" and key:sub(1, 12) == "progressive:" and A.receive_progressive(key, prefix, index) then
    return true
  end
  if DB.items[key] then
    R.grant(key, false, prefix)
    return true
  end
  log("RANDO-ERROR item " .. index .. " is unknown to this RatchetRA version: " .. tostring(key))
  R.say(prefix .. "an item this RatchetRA version does not know (" .. tostring(key) .. ")", { type = "corner", duration = 5 })
  return false
end


-- ------------------------------------------------------------------------------------------------------------
-- level-ups: checks of Archipelago's own, in R.state.ap_levels (saved and merged like RatchetRA's own sets)
-- ------------------------------------------------------------------------------------------------------------
A.WEAPON_LEVEL_MAX = 10          -- Omega weapons go to 10; the world only has locations up to 5
A.HERO_LEVEL_MAX = 100
A.early_events = {}              -- level-ups seen before the save was restored: handled once it is
for _, set in ipairs({ "ap_levels", "ap_progressive" }) do
  local known = false
  for _, name in ipairs(R.MERGE_SETS or {}) do if name == set then known = true end end
  if R.MERGE_SETS and not known then table.insert(R.MERGE_SETS, set) end
end

local function norm(text)
  text = tostring(text or ""):lower():gsub("^weapon_", ""):gsub("^wpn_", "")
  return (text:gsub("[^%a%d]", ""))
end
-- the weapon a level-up event names ("WEAPON_ENFORCER", "Enforcer", ...): RatchetRA's own purchase lookup first
function A.weapon_key(name)
  if RANDO_SHOP and RANDO_SHOP.weapon_of_purchase then
    local ok, key = pcall(RANDO_SHOP.weapon_of_purchase, name)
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
    R.history(string.format("%s reached level %d: checked for Archipelago", label, level))
    R.say(string.format("Archipelago: %s level %d", label, level), { type = "corner", duration = 3 })
  end
  return new
end

-- ------------------------------------------------------------------------------------------------------------
-- progressive weapons (option progressive_weapons): R.state.ap_progressive[<item index>] = "weapon:enforcer"
-- ------------------------------------------------------------------------------------------------------------
-- The slot's progressive_steps says how many copies each weapon has. Copy 1 gives the weapon (the prologue's
-- Burst Pistol is its copy 1), copy k < steps lets it reach level k, and the last copy lifts the cap: level 5, or 10
-- with the Omega upgrade it also gives (when omega_weapons is on and the weapon has one).
--
-- THE CAP. The game's XP table (WeaponConfig.LevelList[].XPRequired) is an array of structs, which rivet_hook can
-- neither read nor write, so the cap works on the weapon's XP instead: RatchetRA's Omega module finds each weapon's
-- record (WeaponItemPrius.XP, +16 from its item id, the same write RatchetRA's own XP rewards use). When the game
-- reports a level-up past the cap (WeaponLevelUpEvent: NewLevel, CurrentXP), the XP is set back to where the capped
-- level began and the difference is held in R.state.ap_wxp[weapon].bank; XP the weapon earns while capped is held
-- the same way. The next copy hands the held XP back a little at a time, so the levels it allows come one by one.
-- NOT VERIFIED IN THE GAME: that the level shown drops back with the XP (RatchetRA's note on its XP rewards: the
-- level may only follow the written XP at the next kill). Without the Omega module's records (or with their layout
-- not trusted) nothing is written: weapons then level as normal and only the level checks wait for the copies.
A.CAP_EVERY = 20                 -- frames between checks of capped weapons
A.BANK_MIN_STEP = 100            -- XP handed back per check at least, once a cap is lifted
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

-- a level-up past the cap: the XP goes back to where the capped level began, the rest is held
function A.hold(w, level, xp)
  local st = A.wxp(w)
  st.hi = (st.hi and math.min(st.hi, xp)) or xp      -- the next level needs this much XP at most
  local now = A.read_xp(w) or xp
  if now <= st.floor then return true end
  if A.write_xp(w, st.floor) then
    st.bank = st.bank + (now - st.floor)
    st.held = true
    R.mark_changed()
    return true
  end
  return false
end

function A.on_weapon_level(fields)
  fields = fields or {}
  local level = math.tointeger(tonumber(fields.NewLevel))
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
  level = math.min(level, A.WEAPON_LEVEL_MAX)
  local label = A.weapon_label(key)
  local cap = A.cap(key)
  local st = A.wxp(key)
  local xp = math.tointeger(tonumber(fields.CurrentXP)) or 0
  if cap and level > cap then
    if A.hold(key, level, xp) then
      R.say(string.format("Archipelago: %s is capped at level %d until its next Progressive item", label, cap),
            { type = "corner", duration = 4 })
      level = st.level                          -- back where the held level began
    else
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
  local level = math.tointeger(tonumber((fields or {}).Level))
  if not level then return 0 end
  if not A.ready() then
    if RANDO_SEED and RANDO_SEED.ap then A.early_events[#A.early_events + 1] = { "hero", fields } end
    return 0
  end
  return A.record_levels("herolevel:", math.min(level, A.HERO_LEVEL_MAX), "Hero")
end

if R.subscribe then
  R.subscribe("WeaponLevelUpEvent", function(ev) A.on_weapon_level(ev.fields) end)
  R.subscribe("HeroLevelUpBeginEvent", function(ev) A.on_hero_level(ev.fields) end)
end

-- a Progressive item arrives (A.deliver)
function A.receive_progressive(key, prefix, index)
  local w = "weapon:" .. key:sub(13)
  if not DB.items[w] then return false end
  local S = R.state
  S.ap_progressive = S.ap_progressive or {}
  S.ap_progressive[tostring(index)] = w
  local n, steps, label = A.copies(w), A.steps(w) or 1, A.weapon_label(w)
  local omega = "omega:" .. w:sub(8)
  local gave = false
  if n == 1 and w ~= "weapon:burst_pistol" then R.grant(w, false, prefix); gave = true end
  if n == steps and A.options.omega_weapons ~= false and DB.items[omega] then R.grant(omega, false, prefix); gave = true end
  local cap = A.cap(w)
  R.history(string.format("Archipelago item %d: Progressive %s (%d of %d)", index, label, n, steps))
  if not gave then
    R.say(prefix .. string.format("Progressive %s: up to level %s", label, cap and tostring(cap) or "max"),
          { type = "corner", duration = 4 })
  end
  -- levels the game already reported but the cap held back
  local st = A.wxp(w)
  local allowed = cap or A.WEAPON_LEVEL_MAX
  if (st.seen or 1) > st.level then
    A.record_levels("weaponlevel:" .. w:sub(8) .. ":", math.min(st.seen, allowed), label)
  end
  if st.held and st.level < allowed then st.held = false end
  R.mark_changed()
  return true
end

-- every A.CAP_EVERY frames: hold the XP of capped weapons, hand held XP back once a cap is lifted
function A.cap_pass()
  if not (A.progressive() and R.state and R.state.ap_wxp and A.ready()) then return end
  for _, w in ipairs(GEN.sorted_keys(R.state.ap_wxp)) do
    local st = R.state.ap_wxp[w]
    local cap = A.cap(w)
    if st.held and cap and st.level >= cap then
      local now = A.read_xp(w)
      if now and now > st.floor and A.write_xp(w, st.floor) then
        st.bank = st.bank + (now - st.floor)
        R.mark_changed()
      end
    elseif (st.bank or 0) > 0 and not st.held and cap and st.level >= cap then
      st.held = true                            -- at the new cap: the rest waits for the next copy
    elseif (st.bank or 0) > 0 and not st.held then
      local now = A.read_xp(w)
      if now then
        local step = math.max(A.BANK_MIN_STEP, ((st.hi or st.floor) - st.floor) // 4)
        local give = math.min(st.bank, step)
        if A.write_xp(w, now + give) then
          st.bank = st.bank - give
          R.mark_changed()
        end
      end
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
function A.tick()
  if A.ready() and #A.early_events > 0 then
    local early = A.early_events
    A.early_events = {}
    for _, e in ipairs(early) do
      if e[1] == "weapon" then A.on_weapon_level(e[2]) else A.on_hero_level(e[2]) end
    end
  end
  local ok, err = pcall(A.cap_pass)
  if not ok then A.caps.error = tostring(err) end
  if A.frames % A.ECONOMY_EVERY == 0 then
    ok, err = pcall(A.apply_economy)
    if not ok then A.econ.error = tostring(err) end
  end
end
pcall(rivet.on_frame, function()
  A.frames = A.frames + 1
  if A.frames % A.CAP_EVERY == 0 then A.tick() end
end)

-- ------------------------------------------------------------------------------------------------------------
-- the client's calls
-- ------------------------------------------------------------------------------------------------------------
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
-- restored=0|1;run=..;econ=off|waiting|on|error;caps=off|waiting|on|error;levels=..[;error=..][;econ_error=..]
-- [;caps_error=..]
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
    "checked=" .. tostring(S and (count(S.collected) + count(S.ap_levels)) or 0),
    "complete=" .. ((S and S.campaign_complete) and "1" or "0"),
    "bolts=" .. tostring(S and R.bolts_collected() or 0),
    "restored=" .. (R.restored and "1" or "0"),
    "run=" .. tostring(S and S.run or 0),
    "econ=" .. A.economy_state(),
    "caps=" .. A.caps_state(),
    "levels=" .. tostring(S and count(S.ap_levels) or 0),
  }
  if A.gen_error then fields[#fields + 1] = "error=" .. A.gen_error:gsub("[;=]", ",") end
  if A.econ.error then fields[#fields + 1] = "econ_error=" .. A.econ.error:gsub("[;=]", ",") end
  if A.caps.error then fields[#fields + 1] = "caps_error=" .. A.caps.error:gsub("[;=]", ",") end
  return table.concat(fields, ";")
end

-- the client names the seed of its slot and passes the slot's options (a table)
function ap_set_seed(text, options)
  if type(text) ~= "string" or text:sub(1, 3) ~= "ap-" then return "bad seed" end
  if type(options) == "table" then A.options = options end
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
  table.sort(keys)
  page = math.max(1, math.tointeger(page) or 1)
  local out = {}
  for i = (page - 1) * A.PAGE + 1, math.min(#keys, page * A.PAGE) do out[#out + 1] = keys[i] end
  return tostring(#keys) .. "|" .. table.concat(out, ",")
end

-- items: list[i] = { key, sender } is the server's item number first + i - 1 (counting from 1). Items already
-- given are skipped; a gap stops the list. Returns how many items have been given in total.
function ap_receive(first, list)
  local S = R.state
  if not A.ready() then return "wait" end
  S.ap_received = S.ap_received or 0
  first = math.tointeger(first) or 1
  for i, entry in ipairs(list or {}) do
    local index = first + i - 1
    if index == S.ap_received + 1 then
      A.deliver(entry[1], entry[2], index)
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
  R.say(text, { type = kind or "corner", duration = 4 })
  return "ok"
end

-- start without the companion: RatchetRA's progress is then NOT saved between game sessions
function ap_start_unsaved()
  if not (RANDO_SEED and RANDO_SEED.ap) then return "no seed" end
  if R.restored then return "already started" end
  return tostring(rando_mark_restored())
end

log("Archipelago bridge " .. A.VERSION .. " loaded (RatchetRA " .. tostring(R.RELEASE) .. ", kit " .. tostring(R.KIT_VERSION) .. ")")
