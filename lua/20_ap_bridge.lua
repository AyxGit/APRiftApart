-- APRiftApart: the Archipelago bridge for RatchetRA (rivet_hook, Lua 5.4).
--
-- Put this file and 08_ap_events.lua in <game folder>\scripts next to RatchetRA's scripts. rivet_hook loads scripts in name order, so it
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
--   * 0.4.6: city ship and pub exit, per-visit hero overrides, Gastropub and Battleplex checks.
--   * 0.4.7: exact story mission checks and read-only mission queries for /story.
--   * 0.4.8: independent story milestones and side missions, delayed boarding, /stuck and landing recovery.
--   * 0.4.9: keep the armor reader and vanity deliveries active when weapon targeting pauses.
--   * 0.4.10: acknowledge only recorded receipts and guard calls against a changed run.
--
-- The client talks to this file through rivet_hook's pipe bridge ([bridge] enabled = true in rivet.toml) with
-- script.exec. Every function the client calls starts with ap_ and returns a string.

AP_BRIDGE = AP_BRIDGE or {}
local A = AP_BRIDGE
A.VERSION = "0.4.10"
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
  if AP_finish_event_setup then AP_finish_event_setup() end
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
local item_notice, show_notice
local function hud_length(text) return (utf8 and utf8.len(text)) or #text end
local CORNER_LIMIT = 28
function R.say(text, opts)
  if type(text) == "string" and (not RANDO_SEED or RANDO_SEED.ap) and
      (text:match("^Randomizer: Omega ready %- %d+ weapons found$")
       or (A.options.omega_weapons == false and text:match("^Randomizer: %d+ weapons found, Omega not trusted yet"))) then
    log(text)
    return
  end
  -- Older AP location, level and shop messages also request the corner.
  -- Queue long ones alongside receipts so the next delivery cannot cover them.
  if type(opts) == "table" and opts.type == "corner" and type(text) == "string" and item_notice
      and hud_length(text) > CORNER_LIMIT and (text:match("^Archipelago: ") or text:match("^AP: ")
      or text:match("^Ms%. Zurkon: ") or text:match("^DeathLink: ")) then
    item_notice(text, false, opts.duration)
    return show_notice()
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
-- RatchetRA v0.75 picks Ratchet at Zurkie's first landing. That leaves Rivet's dialogue playing
-- without Clank. Override only the AP seed's copy of the visit. tools/build_data.py reads this table too.
A.VISIT_HEROES = { scarstu_1 = "rivet" }
-- The Epic VanitySetConfig for ARMOR_ROBOTDISGUISE_SET calls this set
-- "beginning_armor". Only the mask was owned after the Nefarious City pod.
-- tools/build_data.py reads these tables when assigning stable AP IDs.
A.ROBOT_DISGUISE = {
  beginning_armor_head  = {name="Robot Mask",           id="9827564FE7B8F06F"},
  beginning_armor_torso = {name="Robot Disguise Chest", id="A518FE7359C380A0"},
  beginning_armor_legs  = {name="Robot Disguise Boots", id="8FF06EEE40BD44F3"},
}
A.LEGACY_ARMOR_SETS = { punk_armor=true, reaver_armor=true }
local disguise_parts = GEN.sorted_keys(A.ROBOT_DISGUISE)
local function configure_armor(seed)
  if not seed.armor or not A.options.robot_disguise then return end
  local armor = RANDO_ARMOR
  for _, part in ipairs(disguise_parts) do
    local piece = A.ROBOT_DISGUISE[part]
    local key, lid = "armor:"..part, "source:"..part
    local item = DB.items[key]
    assert(item and item.id==piece.id and DB.real_items[key].id==piece.id, "unexpected Robot Disguise data")
    item.name = piece.name
    DB.locations[lid] = {kind="armor_source", armor=key, name="Armor Pod: "..piece.name,
                         holds="filler", progression=false, requires={}, trigger="armor_source"}
    seed.locations[lid] = {in_logic=false}
    if not armor.SOURCE_OF[key] then armor.PIECES[#armor.PIECES+1] = key end
    armor.SOURCE_OF[key] = lid
  end
  -- These six pre-owned bundles have no collectible source in the v0.75
  -- armor table. Older AP slots retain their original catalog.
  for key,lid in pairs(armor.SOURCE_OF) do
    if A.LEGACY_ARMOR_SETS[DB.items[key].set] then seed.locations[lid] = nil end
  end
  seed.ap.robot_disguise = true
end

-- RatchetRA refunds a repeated interception by granting the native piece.
-- An AP pickup can only send a check. Its piece comes through ap_receive.
do
  local armor = RANDO_ARMOR
  if armor and armor.on_event then
    -- A checkpoint can restore a pod after AP has accepted its check. Keep
    -- withholding the native piece until the slot has also received it.
    local desired = armor.desired
    function armor.desired()
      local out = desired()
      if not (A.ready() and RANDO_SEED.armor)
          or (R.config and R.config.armor_intercept == false) then return out end
      local s = R.state
      for _, key in ipairs(armor.PIECES) do
        local lid = armor.SOURCE_OF[key]
        if lid and s.collected[lid] and RANDO_SEED.locations[lid] and not s.inventory[key]
            and not (s.armor_baseline or {})[key] then
          out[#out+1] = DB.items[key].id:upper()
        end
      end
      return out
    end
    local original = armor.on_event
    function armor.on_event(bundle, what)
      local key = armor.BY_ID[bundle]
      if RANDO_SEED and RANDO_SEED.ap then
        local lid = key and armor.SOURCE_OF[key]
        if not (A.ready() and RANDO_SEED.armor and lid and RANDO_SEED.locations[lid])
            or R.state.collected[lid] then return end
      end
      return original(bundle, what)
    end
  end
end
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
    configure_armor(seed)
    seed.start = { items = {}, always = {}, bolts = 0, raritanium = 0 }
    for _, visit in ipairs((seed.hub and seed.hub.destinations) or {}) do
      visit.hero = A.VISIT_HEROES[visit.id] or visit.hero
    end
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
-- Epic 3.630.1.0 activity links and objective graphs. build_data.py exports these
-- same bindings to the AP client. Retain all location IDs from earlier worlds.
A.STORY_STEPS = {
  MIS_NEFCITY_01 = {key="planet:nefarious_city", objective="OBJ_NEFCITY_BAZAAR", label="Reach the Bazaar"},
  MIS_BLIZAR = {key="planet:blizar_prime", objective="OBJ_BLIZAR_OSHA_DROID_SEARCH", label="Find the Science Bots"},
  MIS_MOL_01_FIRST_VISIT = {key="planet:torren_iv", objective="OBJ_MOL_SALVAGE_PIRATES_INVASION_SLINGSHOT_FIRST_USE", label="First Hurlshot traversal"},
  MIS_CORD_01_FIRST_VISIT = {key="planet:cordelion", objective="OBJ_CORD_DRAIN", label="Drain the flooded room"},
  MIS_ARD_01_FIRST_VISIT = {key="planet:ardolis", objective="OBJ_ARD_SAVE_PIERRE", label="Rescue Pierre"},
}
A.SIDE_MISSIONS = {
  MIS_ARD_BAR = "side:ardolis_mapomatic",
  MIS_BLIZAR_OPTIONAL_SURVEYOR = "side:blizar_chef",
  MIS_SARG_GEMQUEST = "side:sargasso_trudi",
  MIS_ZURK_ARENA_BRONZE_CUP = "side:zurkies_bronze",
  MIS_ZURK_ARENA_SILVER_CUP = "side:zurkies_silver",
  MIS_ZURK_ARENA_GOLD_CUP = "side:zurkies_gold",
}
local function independent() return (A.options or {}).independent_checks == true end
-- Each visit's first mission is its story check. The second Sargasso mission in
-- visit 1 is the Clank puzzle, not the invasion. Five visits have two AP IDs.
local story = {}
for _, visit in ipairs(RANDO_CAMPAIGN and RANDO_CAMPAIGN.SEGMENTS or {}) do
  for _, name in ipairs(visit.missions) do story[name] = {} end
  for lid, id in pairs(RANDO_CAMPAIGN.LOCATION_SEGMENT) do
    local loc = DB.locations[lid]
    if id == visit.id and loc and (loc.kind == "planet" or loc.kind == "story") then
      table.insert(story[visit.missions[1]], lid)
    end
  end
  table.sort(story[visit.missions[1]])
end

local function record_location(lid, why, label)
  local S = R.state
  if not RANDO_SEED.locations[lid] or S.collected[lid] then return false end
  local loc = DB.locations[lid]
  S.collected[lid] = true
  S.paid[lid] = true           -- RatchetRA never pays its own item here
  S.banked[lid] = nil
  R.mark_changed()
  A.trace("check", lid, "(" .. tostring(why or (loc and loc.trigger)) .. ")")
  R.history("location " .. lid .. " (" .. tostring(why or (loc and loc.trigger)) .. ") checked for Archipelago")
  R.say("Archipelago: " .. (label or (loc and loc.name) or lid), { type = "corner", duration = 3 })
  return true
end

local collect = R.collect
function R.collect(lid, why)
  local S = R.state
  if not (RANDO_SEED and RANDO_SEED.ap and S) then return collect(lid, why) end
  local loc = DB.locations[lid]
  if loc and (loc.kind == "planet" or loc.kind == "story") then
    -- The parade skip can finish by a successful native write without an event.
    -- Counts, prefixes, a manual finish and advancing to a later planet are not proof.
    if not (lid == "planet:corson_v" and why == "destination corson_intro finished"
        and S.hub and S.hub.prologue_ended and RANDO_CAMPAIGN_RT.mission_state("MIS_INTRO") == 4) then
      return false
    end
  elseif loc and loc.kind == "side" then
    -- In a split slot only the exact mission handler below can record a side check.
    -- Older seeds may have placed progression using the hub's visit fallback.
    if independent() or why == "paid with the planet"
        or (A.options.arena_checks and lid:match("^side:zurkies_")) then return false end
  end
  return record_location(lid, why)
end

local on_finale = R.on_finale
function R.on_finale(name)
  if RANDO_SEED and RANDO_SEED.ap and name ~= "MIS_MEGA_FINALE" then return end
  return on_finale(name)
end

-- ------------------------------------------------------------------------------------------------------------
-- items from the server
-- ------------------------------------------------------------------------------------------------------------
function A.ready()
  local S = R.state
  return RANDO_SEED ~= nil and RANDO_SEED.ap ~= nil and S ~= nil and S.started == true
end

-- v0.75 pauses direct item messages when no actor answers. The armor
-- pickup ring and the helper's vanity request use neither actor messages
-- nor their targets. Keep the pause in place for everything else.
do
  local armor, g = RANDO_ARMOR, RANDO_REAL
  if armor and g then
    local mailbox, aux_tick = armor.mailbox, g.aux_tick
    function armor.mailbox()
      local n = g.native
      if not (n.soft_off and A.ready()) then return mailbox() end
      if not n.dead and n.addr and g.native_probe() and n.version >= g.HELPER_V5 then
        return n.addr
      end
    end

    -- Run inside the normal delivery loop, before its borrowed-node fallback.
    -- Only an exhausted actor list permits this route. A timed-out request,
    -- an unverified vanity function or a busy mailbox must wait.
    function g.aux_tick()
      if aux_tick() then return true end
      if not (g.native.soft_off and A.ready() and R.restored and g.enabled)
          or g.busy or g.aux_busy or g.mission_busy then return false end
      local key = g.pending(false)[1]
      local item = key and DB.real_items[key]
      if not (item and item.kind == "armor" and R.state.inventory[key]) then return false end
      if R.loading or g.frame < (g.settle_until or 0) or not rivet.scene_ready()
          or not g.game_running() or (rivet.hero() or 0) == 0 or g.native_mode() ~= nil then return true end
      local addr = armor.mailbox()
      if not addr or g.u32_at(addr + g.MB.VANITY) ~= 1 then return true end
      local req = g.u32_at(addr + g.MB.REQ)
      if req and req == g.u32_at(addr + g.MB.DONE) then
        g.send_armor(key)
      end
      return true
    end
  end
end

-- Hold only the HUD messages while shopping. Item delivery and DeathLink
-- continue normally. Drop old messages when a different run starts.
local notices, next_notice, vendor_load = {}, 0, nil
item_notice = function(text, routine, minimum)
  -- Center wraps the message and leaves the bottom tutorial prompt alone.
  -- The native center slot ignores the separate 'sub' field.
  local length = hud_length(text)
  local kind = routine and length <= CORNER_LIMIT and "corner" or "center"
  local duration = math.max(minimum or 0, length > 66 and 5 or length > 38 and 4 or 3)
  notices[#notices+1] = {state=R.state, text=text, kind=kind, duration=duration}
  A.trace("item notice", text)
end
show_notice = function()
  if vendor_load ~= (R.loads_seen or 0) then vendor_load = nil end
  if R.loading or vendor_load or not rivet.scene_ready() then return end
  while notices[1] and notices[1].state ~= R.state do table.remove(notices, 1) end
  if not notices[1] or rivet.time() < next_notice or A.state_name() ~= "ready" then return end
  local n = table.remove(notices, 1)
  R.say(n.text, {type=n.kind, duration=n.duration})
  next_notice = rivet.time() + n.duration
end

function A.deliver(key, from, index, name)
  A.before_shop_reward(key)
  local prefix, received = "Archipelago: ", nil
  if type(from) == "string" and from ~= "" then
    received = function(label, detail)
      local item = (type(name) == "string" and name ~= "") and name or label
      local currency = detail == "payout queued"
      item_notice("Received " .. item .. " from " .. from .. (detail and not currency and (" - " .. detail) or ""), currency)
    end
  end
  A.trace("item", index, tostring(key), "from", tostring(from))
  local kind, amount = GEN.parse_filler(key)
  if kind == "xp" then return A.deliver_xp(amount, prefix, index, received) end
  if kind then
    local cur = DB.filler and DB.filler[kind] and DB.filler[kind].item
    local ok = cur and RANDO_REAL and RANDO_REAL.give_currency and RANDO_REAL.give_currency(cur, amount, "ap:" .. index)
    if not ok then return false, "currency could not be queued" end
    if kind == "raritanium" then A.rari_given[#A.rari_given + 1] = { amount = amount, frame = A.frames } end
    local label = (cur and DB.items[cur] and DB.items[cur].name) or kind
    R.history(string.format("Archipelago item %d: %d %s", index, amount, label))
    local text = string.format("%d %s", amount, label)
    if received then pcall(received, text, "payout queued")
    else pcall(R.say, prefix .. text, { type = "corner", duration = 3 }) end
    return true
  end
  if type(key) == "string" and key:sub(1, 12) == "progressive:" then
    return A.receive_progressive(key, prefix, index, received)
  end
  if DB.items[key] then
    -- RatchetRA's grant normally returns nil. Its saved entitlement is what
    -- allows the native queue to resume after a reload.
    local item, s = DB.items[key], R.state
    if R.grant(key, received ~= nil, prefix) == false or
        not (s.inventory[key] or s.tracked[key] or (item.category == "coordinates" and s.access[item.planet])) then
      return false, "grant was not recorded"
    end
    A.shop_owned(key, "Archipelago item " .. index)
    if received then received(DB.items[key].name) end
    return true
  end
  return false, "unknown to this RatchetRA version"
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
for _, set in ipairs({ "ap_levels", "ap_progressive", "ap_shop", "ap_removed", "ap_manual",
                       "ap_objective_checks", "ap_arena_wins", "ap_story_steps" }) do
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
-- check still waits for the copy. During an inventory rebuild the per-weapon lock cannot run.
-- Each weapon's record is corrected separately, including damage after a switch.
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
-- Epic Ardolis: the Enforcer's slot bytes were EA 03 13 3E. The first
-- two bytes matched its WeaponAddedEvent (1002). Reading all four made
-- v0.75 reject the record even as its XP matched every award. Only accept
-- this case for an AP weapon in the hero's verified GameWeaponItem list.
local function padded_xp_holder(O, w)
  local inv, name = O.inv, w:sub(8)
  local rec = inv and inv.records and inv.records[name]
  if not (rec and rec.class == "GameWeaponItem" and inv.route == "type data" and inv.hero_owned
      and O.ddl_layout and O.ddl_layout.verified and O.REL.xp == 16 and O.REL.itemid == 12
      and A.ready() and not R.loading and A.progressive() and R.state.inventory[w] and A.copies(w) > 0)
      then return nil end
  local text = rivet.read(string.format("%X",rec.id_at),20)
  local data = text:gsub("%s",""):gsub("%x%x",function(h) return string.char(tonumber(h,16)) end)
  if #data ~= 20 then return nil end
  local id, count, slot, high, xp = string.unpack("<I8I4I2I2I4",data)
  if string.format("%016X",id) ~= O.ID_OF[name] or count ~= 1 or high == 0
      or slot < 1001 or slot > 1099 or xp == 0 or xp > O.XP_MAX then return nil end
  return {w=name, rec=rec, xp=xp}
end
function A.read_xp(w)
  local O = A.xp_access()
  if not O then return nil end
  local ok, h = pcall(O.xp_holder, w:sub(8))
  if ok and not h then ok, h = pcall(padded_xp_holder, O, w) end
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

-- Damage can arrive after a weapon switch. Use the award's own weapon name.
-- Read the live record on the next game frame, outside the event callback.
function A.on_weapon_xp(fields)
  if not (fields and A.ready() and A.progressive()) then return end
  local w = A.weapon_key(fields.WeaponName)
  if not w or A.copies(w) == 0 then return end
  local cap, st = A.cap(w), A.wxp(w)
  local locked = cap and st.level >= cap
  A.trace("weapon XP", w, fields.Amount, "total", fields.CareerAmount,
      "level", st.level, "cap", cap or "none", locked and "locked" or "earning")
  if locked then
    A.caps.pending = A.caps.pending or {}
    A.caps.pending[w] = R.state
  end
end

function A.check_xp_awards()
  local pending = A.caps.pending
  A.caps.pending = nil
  if not A.ready() or not A.progressive() or R.loading then return end
  for w, state in pairs(pending) do
    if state == R.state then
      local cap = A.cap(w)
      if cap and A.wxp(w).level >= cap and not A.lock(w) then
        A.trace("XP lock waiting for inventory", w)
        A.caps.missed = (A.caps.missed or 0) + 1
      end
    end
  end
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
-- Raritanium milestones. On Epic 3.630.1.0 NewRaritanium is a running subtotal.
-- Two factory events reported 8 then 9 while TotalRaritanium went from 30 to 31.
-- Save the last native reading separately from the amount credited to the slot.
-- The factory Spybot's 150 AP payout did not raise the reading. Still exclude a
-- matching grant if a different delivery path does emit a gain event.
-- ------------------------------------------------------------------------------------------------------------
A.RARITANIUM_STEP = 25
A.RARITANIUM_GIVEN_FRAMES = 36000  -- how long a given amount waits for its event (~10 minutes)
A.rari_given = {}                  -- { amount = ..., frame = ... } given by Archipelago, its event not seen yet

function A.on_raritanium(fields)
  local n = tonumber((fields or {}).NewRaritanium)
  if not (n and n > 0 and RANDO_SEED and RANDO_SEED.ap) then return 0 end
  if not A.ready() then
    A.early_events[#A.early_events + 1] = { "raritanium", fields }
    return 0
  end
  n = math.floor(n + 0.5)
  local S, total = R.state, tonumber(fields.TotalRaritanium)
  if total and total > 0 then
    total = math.floor(total + 0.5)
    local previous = S.ap_raritanium_total
    -- Bound the first gain by the reported subtotal so a pre-existing
    -- balance cannot pay checks. Never count a repeated reading twice.
    n = math.min(n, total - (previous or 0))
    if total ~= previous then
      S.ap_raritanium_total = total
      R.mark_changed()
    end
    if n <= 0 then return 0 end
  end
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

-- APB1 is independent of the script-action armor ring. A1 uses a physical
-- PickupVanity instead. Only hold Robot Pirate Boots for the current hero
-- on Scarstu, and only in a slot that actually shuffled that location.
do
  local magic, target, counter = 0x174, 0x178, 0x17c
  local item, source = "armor:pirate_legs", "source:pirate_legs"
  local watch, initialized
  A.boot_guard = "inactive"
  function A.guard_arena_boots()
    local s = R.state
    local eligible = A.ready() and R.restored and not R.loading and RANDO_SEED.armor
        and A.options.armor_pods ~= false and RANDO_SEED.locations[source]
        and s.current_planet == "scarstu" and not s.inventory[item]
        and not (s.armor_baseline or {})[item]
        and not (R.config and R.config.armor_intercept == false)
    if not eligible and not watch and initialized then return end
    local addr, read = A.shop_channel(), RANDO_REAL.u32_at
    if not addr then return end
    if read(addr + magic) ~= 0x31425041 then
      initialized = true
      A.boot_guard = "APB1 unavailable"
      return
    end
    local held = read(addr + counter)
    if not held then return end
    -- A counter from a previous seed, save or script session is never a check.
    if watch and watch.addr == addr and watch.state == s and watch.run == s.run
        and held ~= watch.held and A.ready() and R.restored then
      record_location(source, "Robot Pirate Boots withheld at the Scarstu pickup")
      A.trace("APB1 held Robot Pirate Boots", held)
    end
    local hero = eligible and rivet.hero() or 0
    if read(addr + target) ~= hero then
      shop_write(addr + target, hero, 4)
      A.trace("APB1 Scarstu boots target", hero)
    end
    initialized = true
    if hero == 0 then
      watch = nil
      A.boot_guard = "inactive"
    else
      watch = {state=s, run=s.run, addr=addr, held=held}
      A.boot_guard = "armed"
    end
    A.boots_held = held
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

-- Shared helpers for the two native menus. Verify the old values before a
-- batch and read back every write. Neither menu resizes or replaces storage.
do
  local hex, bytes = {}, {}
  for i=0,255 do
    local c, h = string.char(i), string.format("%02X",i)
    bytes[h], hex[c] = c, h
  end
  local function read(p,n)
    assert(p >= 0x10000 and p < 0x800000000000 and n <= 512, "bad menu address")
    local data = assert(rivet.read(string.format("%X",p),n), "menu read failed")
    data = data:upper():gsub("%s",""):gsub("%x%x",bytes)
    assert(#data == n, "short menu read")
    return data
  end
  local function write(p,data)
    local s = data:gsub(".",function(c) return hex[c].." " end)
    assert(rivet.write(string.format("%X",p),s:sub(1,-2)) ~= false and read(p,#data)==data, "menu write failed")
  end
  local function u32(data,i) return (string.unpack("<I4",data,i+1)) end
  local function ptr(data,i) return (string.unpack("<I8",data,i+1)) end
  local function hash(s) return rivet.hash(s) & 0xffffffff end
  local function commit(changes)
    for _, c in ipairs(changes) do assert(read(c[1],#c[2])==c[2], "menu changed") end
    for i,c in ipairs(changes) do
      local ok, err = pcall(write,c[1],c[3])
      if not ok then
        for j=i,1,-1 do pcall(write,changes[j][1],changes[j][2]) end
        error(err)
      end
    end
  end

  -- Epic 3.630.1.0. The cockpit tests PlanetMenuData.ShowInMenu before
  -- adding a destination. Leave the native mission requirements and the
  -- hub's landing checks intact, including scripted rifts during combat.
  do
    -- LevelEnum -> planet and name hash. Physical row order is unrelated.
    local planets = {"corson_v","nefarious_city","sargasso","scarstu","savali",
                     "blizar_prime","torren_iv","cordelion","ardolis","viceron"}
    local hashes = {0xa585b244,0xa569e5ec,0xf1f7a43f,0xd9ead93d,0x5c396d56,
                    0x4be1c420,0x20a8471b,0xcf087384,0xc4a4a329,0xf1b58a60}
    local menu = {hidden={}}
    A.menu_status = "inactive"
    local function filter(addr, locked)
      local base = ptr(read(addr+0x30,8),0)
      local sys = base+0x51384b0
      assert(base>=0x10000 and base%0x10000==0
          and read(base+0x60847b,4)=="\x80\x78\x78\x00"
          and ptr(read(base+0x2f08360+8*17,8),0)==base+0x6092d0
          and ptr(read(sys,8),0)==base+0x2fa2fb8, "unsupported cockpit layout")
      local hdr, current = read(sys+0x28,12), u32(read(sys+0x90,4),0)
      local rows, n = ptr(hdr,0), u32(hdr,8)
      assert(n==#planets and rows>=0x10000 and rows%8==0 and current<n, "invalid planet table")
      local owned = menu.base==base and menu.rows==rows and menu.hidden or {}
      local seen, hidden, changes, names = {}, {}, {}, {}
      for i=0,n-1 do
        local row = rows+0x1b0*i
        local id, flag = read(row,8), read(row+0x78,1)
        local level = u32(id,4)
        assert(hashes[level]==u32(id,0) and not seen[level], "unknown or duplicate planet")
        assert(flag=="\0" or flag=="\1", "invalid ShowInMenu")
        seen[level] = true
        if i~=current and locked & (1<<level)~=0 then
          if flag=="\1" then changes[#changes+1] = {row+0x78,flag,"\0"} end
          if flag=="\1" or owned[level] then
            hidden[level] = true
            names[#names+1] = planets[level]
          end
        elseif owned[level] and flag=="\0" then
          changes[#changes+1] = {row+0x78,flag,"\1"}
        end
      end
      if #changes>0 then
        assert(read(sys+0x28,12)==hdr and u32(read(sys+0x90,4),0)==current, "planet table changed")
        commit(changes)
      end
      menu.base, menu.rows, menu.hidden = base, rows, hidden
      if #changes>0 then A.trace("cockpit flags changed",#changes) end
      return #names>0 and "hidden "..table.concat(names,", ") or "no rows hidden"
    end

    -- rivet_hook closes the Lua VM on script reload. Release only our flags
    -- after rechecking the live table, never by writing cached addresses.
    setmetatable(menu, {__gc=function()
      if not next(menu.hidden) or R.loading then return end
      local addr = A.shop_channel()
      if addr then pcall(filter,addr,0) end
    end})
    local last, load, retry = nil, nil, 0
    function A.refresh_planet_menu()
      local s, H = R.state, RANDO_HUB
      if R.loading or not rivet.scene_ready() then return end
      local active = R.restored and A.state_name()=="ready" and H and H.enabled() and s.access
      if not active and not next(menu.hidden) then A.menu_status="inactive"; last=nil; return end
      local locked = 0
      if active then
        -- Keep the parade, city exit, fixed Scarstu route and current planet.
        for level=3,#planets do
          local pid = planets[level]
          if pid~="scarstu" and pid~=s.current_planet and not s.access[pid] then
            locked = locked | (1<<level)
          end
        end
      end
      if last==locked and load==R.loads_seen and A.frames<retry then return end
      local addr = A.shop_channel()
      if not addr then A.menu_status="waiting for helper"; return end
      last, load, retry = locked, R.loads_seen, A.frames+300
      local ok, result = pcall(filter,addr,locked)
      A.menu_status = ok and result or "skipped: "..tostring(result)
    end
  end

  -- Native purchase locks, 3.630.1.0. Leave MissionShow, ObjectiveShow, prices,
  -- weapon IDs and upgrades untouched. The menu reads the actual unlock strings
  -- as well as their hashes. Use an unreachable local requirement of EXACTLY the
  -- original length.
  local vendor = "AE5CE1E22662E244"
  local names, original = {}, {}
  names[DB.items["weapon:burst_pistol"].id:upper()] = "burst_pistol"
  for _, w in ipairs(A.VENDOR_WEAPONS) do names[DB.items["weapon:"..w].id:upper()] = w end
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
  R.subscribe("WeaponXPEvent", function(ev) A.on_weapon_xp(ev.fields) end)
  R.subscribe("WeaponLevelUpEvent", function(ev) A.saw("WeaponLevelUpEvent", ev.fields); A.on_weapon_level(ev.fields) end)
  R.subscribe("HeroLevelUpBeginEvent", function(ev) A.saw("HeroLevelUpBeginEvent", ev.fields); A.on_hero_level(ev.fields) end)
  -- The Phantom guard already uses RatchetRA's GadgetItemAddedEvent below.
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
A.shared_events = AP_finish_event_setup and AP_finish_event_setup() or 0
log("event callback slots saved", A.shared_events)

-- a Progressive item arrives (A.deliver)
function A.receive_progressive(key, prefix, index, received)
  local w = "weapon:" .. key:sub(13)
  if not DB.items[w] then return false, "unknown progressive item" end
  local S = R.state
  S.ap_progressive = S.ap_progressive or {}
  S.ap_progressive[tostring(index)] = w
  local n, steps, label = A.copies(w), A.steps(w) or 1, A.weapon_label(w)
  local omega = "omega:" .. w:sub(8)
  local gave = false
  if n == 1 then
    if R.grant(w, received ~= nil, prefix) == false or not S.inventory[w] then
      S.ap_progressive[tostring(index)] = nil
      return false, "base grant was not recorded"
    end
    gave = true
    A.shop_owned(w, "Archipelago item " .. index)
  end
  if n == steps and A.options.omega_weapons ~= false and DB.items[omega] then
    if R.grant(omega, received ~= nil, prefix) == false or not S.inventory[omega] then
      S.ap_progressive[tostring(index)] = nil
      return false, "Omega grant was not recorded"
    end
    gave = true
  end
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

-- A level can bring 16 configs. Reading all of them in one frame repeatedly
-- exceeded the hook's budget on Epic. Keep only ids between frames and
-- discard unfinished work on a load. XP caps never change the slot's rate.
function A.apply_economy()
  local batch = A.econ.batch
  A.econ.batch = nil
  if not (RANDO_SEED and RANDO_SEED.ap) or R.loading or not A.economy_wanted() then return end
  if not (rivet.configs and rivet.config and rivet.config_set) then
    A.econ.error = "this rivet_hook has no config functions"
    return
  end
  if not batch or batch.load ~= R.loads_seen then
    local ok, list = pcall(rivet.configs, A.ECONOMY_CONFIG)
    if not ok or type(list) ~= "table" then
      A.econ.error = "rivet.configs: " .. tostring(list)
      return
    end
    batch = {ids={}, first=1, seen=0, writes=0, load=R.loads_seen}
    for _, c in ipairs(list) do batch.ids[#batch.ids+1] = c.id end
  end
  local last = math.min(#batch.ids, batch.first + 1)
  for i = batch.first, last do
    local id = batch.ids[i]
    local ok, cfg = pcall(rivet.config, id)
    if ok and type(cfg) == "table" then
      batch.seen = batch.seen + 1
      local mine = A.econ.written[id] or {}
      A.econ.written[id] = mine
      for option, fields in pairs(A.ECONOMY) do
        local m = A.multiplier(option)
        for _, field in ipairs(fields) do
          local current, done = tonumber(cfg[field]), mine[field]
          local ours = current and done and math.abs(current - done.value) < 1e-4
          if current and (m ~= 1 or ours) then
            local base = ours and done.base or current
            local value = m == 1 and base or (base > 0 and base or 1.0) * m
            if math.abs(current - value) >= 1e-4 then
              -- A timeout can interrupt Lua just after the native write.
              -- Record its target first so a retry cannot multiply it again.
              mine[field] = {base=base, value=value}
              local wrote, err = pcall(rivet.config_set, id, field, value)
              if wrote and err ~= false then
                batch.writes = batch.writes + 1
              else
                batch.error = "rivet.config_set " .. field .. ": " .. tostring(err)
              end
            end
          end
        end
      end
    else
      batch.error = "rivet.config: " .. tostring(cfg)
    end
  end
  if last < #batch.ids then
    batch.first, A.econ.batch = last + 1, batch
    return
  end
  A.econ.configs, A.econ.error = batch.seen, batch.error
  if batch.writes > 0 then
    A.econ.writes = A.econ.writes + batch.writes
    A.trace("economy", batch.writes, "fields", batch.seen, "records")
    log(string.format("multipliers written to %d field(s) of %d %s", batch.writes, batch.seen, A.ECONOMY_CONFIG))
  end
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
-- RatchetRA can time out while the player is still watching the opening or idle.
-- Wait for the actual pickup in AP. Leave the post-wrench release fallback intact.
do
  local H = RANDO_HUB
  if H and H.begin_hub and H.begin_hub ~= H.ap_begin then
    local begin_hub = H.begin_hub
    function H.begin_hub(...)
      local ss = H.session
      if A.ready() and ss and ss.new_game and not ss.wrench then return false end
      return begin_hub(...)
    end
    H.ap_begin = H.begin_hub
  end
end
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

-- A ship return during the Bazaar clears h.current in RatchetRA. Keep its scheduled return
-- to Ratchet, then restore the unfinished visit before the hub enables every destination.
-- The story's own rifts never select a destination in the planet menu.
do
  local H = RANDO_HUB
  if H and H.at_hub and H.at_hub ~= H.ap_return then
    local at_hub = H.at_hub
    function H.at_hub(...)
      local h = A.ready() and H.state()
      local city = h and h.obj and h.obj.MIS_NEFCITY_01
      local from_menu = H.menu and H.menu.planet == "nefarious_city" and rivet.time() - H.menu.at <= H.MENU_WINDOW
      local resume = city and city.s == 1 and h.started and not h.done.nefcity_1
          and R.state.current_planet == "nefarious_city" and (from_menu or h.ap_city_away)
      local result = at_hub(...)
      if resume and h.phase == "hub" and not h.current then
        h.current = "nefcity_1"
        h.ap_city_away = nil
        H.menu = nil
        R.mark_changed()
        -- The flight itself left planetary travel enabled on Epic. Only turn it back off
        -- for the resumed city story, where a scripted rift must not become a ship landing.
        local D = RANDO_CAMPAIGN_RT
        if D and D.native_ok("travel_set") then
          D.mission_call("travel_set", nil, function(r) A.trace("city travel reset", r.code, r.after) end, 0)
        end
      end
      return result
    end
    H.ap_return = H.at_hub
  end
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
-- The first pub meeting has a separate objective. Wait for its post-meeting step before sending
-- the check. A hub destination finish or a skipped objective alone must never pay it.
-- A state-2 notification can also accompany a skip. Accept an explicit non-skipped
-- completion, or a start -> done -> next objective sequence within this mission.
local function story_step(mission, objective, event)
  local step = A.STORY_STEPS[mission]
  if not (step and independent() and A.ready() and type(objective) == "string" and objective ~= "") then return end
  local S = R.state
  if S.collected[step.key] then return end
  local previous = (S.ap_story_steps or {})[step.key]
  local next_step
  if objective == step.objective then
    if event == "skip" then next_step = "skipped"
    elseif event == 1 then next_step = "active"
    elseif event == 2 and previous == "active" then next_step = "pending"
    elseif event == "complete" and previous ~= "skipped" then next_step = "complete" end
  elseif event == 1 and previous == "pending" then
    next_step = "complete"
  end
  if not next_step or previous == next_step then return end
  S.ap_story_steps = S.ap_story_steps or {}
  S.ap_story_steps[step.key] = next_step
  R.mark_changed()
  if next_step == "complete" then
    record_location(step.key, mission .. "/" .. step.objective, step.label)
  end
end

local PUB_MISSION = "MIS_ZURK_01_VISIT_01"
local PUB_MEETING = "OBJ_ZURK_03_PUB_ZURKON_CINE"
local PUB_AFTER = "OBJ_ZURK_03_PUB_POST_MEET_ZURKON_CINE"
local PUB_CHECK = "objective:scarstu_pub"
local function pub_enabled()
  return RANDO_SEED and RANDO_SEED.ap and R.state and (A.options or {}).story_objective_checks == true
end
local function pub_step(mission, objective, state)
  if mission ~= PUB_MISSION or not pub_enabled() then return end
  local S = R.state
  if S.ap_objective_checks and S.ap_objective_checks[PUB_CHECK] then return end
  if objective == PUB_MEETING and state == 1 then
    S.ap_pub_step = "started"
  elseif objective == PUB_MEETING and state == 2 and S.ap_pub_step == "started" then
    S.ap_pub_step = "done"
  elseif objective == PUB_AFTER and state == 1 and S.ap_pub_step == "done" then
    S.ap_pub_step = nil
    S.ap_objective_checks = S.ap_objective_checks or {}
    S.ap_objective_checks[PUB_CHECK] = true
    A.trace("check", PUB_CHECK)
    item_notice("Gastropub Meeting", true)
  else
    return
  end
  R.mark_changed()
end
if R.subscribe then
  R.subscribe("MissionObjectiveCompleteEvent", function(ev)
    local f = ev.fields or {}
    if f.IsSkipping == true or tonumber(f.IsSkipping) == 1 then
      story_step(f.MissionName, f.ObjectiveName, "skip")
    elseif f.IsSkipping == false or tonumber(f.IsSkipping) == 0 then
      story_step(f.MissionName, f.ObjectiveName, "complete")
    end
    if pub_enabled() and f.MissionName == PUB_MISSION and f.ObjectiveName == PUB_MEETING
        and (f.IsSkipping == true or tonumber(f.IsSkipping) == 1) then
      R.state.ap_pub_step = nil
      R.mark_changed()
    end
  end)
end

-- One location per distinct victory, in win order. The Epic mission list has six A, four B
-- and five C entries, so suffixes cannot safely be treated as the menu's cup and row numbers.
local function count(t) local n = 0; for _ in pairs(t or {}) do n = n + 1 end; return n end
local on_mission_state = R.on_mission_state
function R.on_mission_state(name, state, ...)
  if RANDO_SEED and RANDO_SEED.ap and R.state and type(name) == "string" and (state == 3 or state == 4) then
    -- RatchetRA treats cleaning (3) as finished and counts arbitrary mission
    -- prefixes. Only a finished event for a registered mission is authoritative.
    if state ~= 4 or not A.ready() then return false end
    local side = A.SIDE_MISSIONS[name]
    if side and (independent() or side:match("^side:zurkies_")) then
      return record_location(side, "mission " .. name)
    end
    -- On Epic A1 gives the boots outside the armor helper. Polling catches
    -- a new pair, but ignores pieces the player already received from AP.
    -- Only a completed A1 can stand in for that missing pickup signal.
    if name == "MIS_ZURK_ARENA_CHALLENGE_A1" and RANDO_SEED.armor
        and R.state.inventory["armor:pirate_legs"] then
      record_location("source:pirate_legs", "A1 completed with Robot Pirate Boots already received")
    end
    local challenge = (A.options or {}).arena_checks and name:match("^MIS_ZURK_ARENA_CHALLENGE_([ABC][1-6])$")
    if challenge then
      local S = R.state
      S.ap_arena_wins = S.ap_arena_wins or {}
      local n = count(S.ap_arena_wins)
      if S.ap_arena_wins[challenge] or n >= 15 then return false end
      S.ap_arena_wins[challenge] = true
      R.mark_changed()
      A.trace("check", "arena:" .. (n + 1), name)
      item_notice("Battleplex " .. (n + 1) .. "/15", true)
      return true
    end
    if not story[name] then
      A.trace("unmapped mission", name)
      return false
    end
    local step = independent() and A.STORY_STEPS[name]
    for _, lid in ipairs(story[name]) do
      if not step or lid ~= step.key then record_location(lid, "mission " .. name) end
    end
  end
  return on_mission_state(name, state, ...)
end

-- Story objectives seen (0.4.1). Every objective the game reports done
-- (ObjectiveStateChangedEvent, ObjectiveState 2) is recorded in R.state.ap_objectives["<mission>/<objective>"] = its
-- order, saved with RatchetRA's state, and listed by ap_objectives (the client adds them to /report).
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
    story_step(mission, objective, state)
    pub_step(mission, objective, state)
    return on_objective(mission, objective, state, ...)
  end
end

-- Early city ship and the first Battleplex exit (Epic 3.630.1.0). Never save scene handles.
-- Discover the game's actions again after a load, then validate each target before signalling.
do
  local H = RANDO_HUB
  local CITY, PAD = "nefarious_city", "CHK_NEFCITY_SHIP"
  local POST = "OBJ_ZURK_03_PUB_POST_MEET_ZURKON_CINE"
  local seen, retry, warp_until, request = nil, 0, 0, nil
  local missed_return
  -- On the city finale's automatic trip this checkpoint reports Loaded and
  -- scene_ready throughout Rivet's cutscene. Returning there can unload the
  -- floor under the hero. Normal control starts at the _POSTCINE checkpoint.
  local SARG_INTRO = "CHK_SARG_01_LEGACY_START"
  -- A rejected flight can report a planet change or load a checkpoint in
  -- the tunnel. Wait for the destination to settle before returning to the
  -- pad, including when the hub rejects automatic travel after a mission.
  -- The hub leaves rifts within an active mission alone.
  if H and H.go_home and H.go_home ~= H.ap_home then
    local go_home = H.go_home
    function H.go_home(why, ...)
      local s = R.state
      local pid = s and s.current_planet
      if not (A.ready() and H.enabled() and pid and pid ~= CITY
          and (why == "no Coordinates for " .. pid
            or (why == "the game's own travel to " .. pid and s.access and not s.access[pid]))) then
        return go_home(why, ...)
      end
      local h, run, start = H.state(), s.run, H.frame
      missed_return = nil
      local function same_run()
        return s == R.state and s.run == run and h == H.state() and A.ready() and H.enabled()
      end
      local function verify_pad()
        if not same_run() or s.current_planet ~= CITY or H.menu or H.launch or H.expect
            or request or H.frame - start > 2400 then return end
        local cp = RANDO_TRAVEL and RANDO_TRAVEL.last_checkpoint
        if not cp or cp.planet ~= CITY or R.loading or not rivet.scene_ready() or H.hero_job then
          H.after(15, verify_pad, "AP waiting for city pad")
          return
        end
        if cp.name ~= PAD then return end
        -- The city can report the pad loaded while the hero is still falling at
        -- the other planet's coordinates. Retry once, only on a failed return.
        local hero = rivet.hero()
        if not hero or hero == 0 then return end
        local x, y, z = rivet.position(hero)
        if y and y < -60 and (x+99)^2 + (z+162)^2 > 100^2 then
          H.go(CITY, PAD, nil, false, "AP recover failed ship landing")
        end
      end
      local function send_back()
        if not same_run() or pid ~= s.current_planet or H.expect or H.menu or request then return end
        local cp = RANDO_TRAVEL and RANDO_TRAVEL.last_checkpoint
        -- Loaded describes how this checkpoint fired. The game can report
        -- true then false for the same checkpoint while the scene stays ready.
        local here = cp and cp.planet == pid and cp.name
        local intro = pid == "sargasso" and here == SARG_INTRO
        local landed = here and not here:find("TRANSITION", 1, true) and not intro
        if R.loading or not rivet.scene_ready() or not landed or (cp.frame and RANDO_TRAVEL.frame - cp.frame < H.SETTLE * 2) then
          -- A long cinematic must not consume the landing timeout.
          if intro then start = H.frame end
          if H.frame - start < 5400 then
            H.after(15, send_back, "AP waiting for landing")
          else
            missed_return = {state=s, run=run, planet=pid}
            item_notice("Archipelago: use /ship to return after landing.")
          end
          return
        end
        if not H.go(CITY, PAD, nil, false, "AP locked destination") then return go_home(why) end
        if h.current == "nefcity_1" and not h.done.nefcity_1 then
          h.current, h.ap_city_away = nil, true
          R.mark_changed()
        end
        start = H.frame
        H.after(H.SETTLE, verify_pad, "AP verify ship landing")
      end
      send_back()
      return true
    end
    H.ap_home = H.go_home
  end
  -- Ship landing positions from Epic 3.630.1.0 level data. These are only
  -- touchdown guards. Resolve the destination from the live visit and catalog.
  local pads = {
    CHK_SARG_GELFACTORY_LANDINGPAD = {149.99, 9.30, -329.70},
    CHK_ZURK_LANDING_SHIP = {1, 7, 42},
    CHK_SAV_01_LANDING = {-506.99, 356.02, 173.37},
    CHK_BLIZAR_B_LANDINGPAD_DESTROYED = {30.19, 32.12, 74.33},
    CHK_BLIZAR_A_LANDINGPAD = {29.19, 32.13, 72.48},
    CHK_MOL_START = {-164.41, 108.13, 200.05},
    CHK_CORD_A_START = {-201.80, 190.54, 25.11},
    CHK_ARD_START = {20.48, 2.35, 26.41},
    CHK_ZORDOOM_START = {-136.04, 1.76, 797.88},
  }

  -- A visit can have multiple intros. Only resume a playable post-scene
  -- objective that uniquely matches a registered opening on this planet.
  local function resume_point(d, objective)
    local catalog = RANDO_TRAVEL.catalog
    local entries = catalog and catalog.done and catalog.planets[d.planet]
    if not entries then return end
    local openings = {}
    for _, cp in ipairs(H.intros_of(d)) do openings[cp] = true end
    local opening = H.opening_cp(d)
    if opening then openings[opening] = true end
    local found
    for name in pairs(entries) do
      local base = name:match("^(CHK_.+)_POSTCINE$") or name:match("^(CHK_.+)_POSTINTRO$")
      if base and openings[base] and entries[base]
          and name:gsub("^CHK_", "OBJ_"):gsub("_LEGACY_", "_") == objective then
        if found then return end
        found = name
      end
    end
    return found
  end

  local trip, incident, combat_hint
  local PAD_SETTLE_SECONDS = 2.1
  -- The menu event only reports the choice. The Epic helper runs the
  -- checked native reload on the game thread, with the game's own last ID.
  local CP = {magic=0x15c, req=0x160, done=0x164, result=0x168, expected=0x16c, current=0x170}
  local function restart_opening(s, h, cp, hero)
    local addr = A.shop_channel()
    local read = RANDO_REAL and RANDO_REAL.u32_at
    if not addr or not read or read(addr + CP.magic) ~= 0x31504341 then return false end
    local hash = cp.hash
    if not hash or hash == 0 or RANDO_TRAVEL.hash_names[hash] ~= cp.name
        or read(addr + CP.current) ~= hash or A.purchases[1] or H.ladder then return false end
    local seq = read(addr + CP.req)
    if not seq or read(addr + CP.done) ~= seq then return false end
    local req, run, visit, deaths = (seq + 1) & 0xffffffff, s.run, h.current, A.dl.deaths
    local ok = pcall(function()
      shop_write(addr + CP.expected, hash, 4)
      shop_write(addr + CP.req, req, 4)
    end)
    if not ok then return false end
    A.trace("travel", "requested native restart", cp.name, req)
    H.after(H.SETTLE, function()
      if A.shop_channel() ~= addr or read(addr + CP.req) ~= req then return end
      if read(addr + CP.done) ~= req then
        -- Cancel a stalled request rather than letting it run on some later load.
        pcall(shop_write, addr + CP.expected, 0, 4)
        A.trace("travel", "restart timed out", req)
        return
      end
      local result = read(addr + CP.result)
      if s ~= R.state or s.run ~= run or h ~= H.state() or h.current ~= visit or h.done[visit]
          or not A.ready() or R.loading or not rivet.scene_ready() or A.dl.deaths ~= deaths
          or s.current_planet ~= cp.planet or H.menu or H.expect or request
          or read(addr + CP.current) ~= hash then return end
      local now = rivet.hero()
      if result == 1 and now and now ~= 0 and now ~= hero then
        A.trace("travel", "restart changed hero", cp.name, req)
      else
        A.trace("travel", "restart unconfirmed", cp.name, result)
        item_notice("If stuck, use Restart from Last Checkpoint.")
      end
    end, "AP check native restart")
    return true
  end

  local function resume_landing(m, s)
    local pid, pad = m.planet, pads[m.dest]
    if not pad or not s.access[pid] then return end
    local h, run, start = H.state(), s.run, H.frame
    local d = h.current and H.dest(h.current)
    if not (d and d.kind == "planet" and d.visit == 1 and d.planet == pid) then return end
    local mission = d.missions[1]
    local obj = h.obj[mission]
    local target = obj and obj.s == 1 and resume_point(d, obj.o)
    if not target or target == m.dest then return end
    local objective, grounded, staged, placed = obj.o, nil, nil, nil
    trip = m
    A.trace("travel", d.id, m.dest, "expects", target)
    local function check_pad()
      local current = h.obj[mission]
      if trip ~= m or s ~= R.state or s.run ~= run or h ~= H.state() or not A.ready()
          or not H.enabled() or s.current_planet ~= pid or not s.access[pid]
          or h.current ~= d.id or h.phase ~= "away" or H.expect or H.menu or H.return_at or request
          or h.done[d.id] or s.collected["planet:" .. pid] or H.frame - start > 3600
          or not current or current.s ~= 1 or current.o ~= objective
          or (s.ap_objectives or {})[mission .. "/" .. objective] then return end
      local cp = RANDO_TRAVEL.last_checkpoint
      if R.loading or H.launch or H.hero_job or not rivet.scene_ready()
          or not cp or cp.planet ~= pid or not cp.name or cp.name:find("^CHK_TRANSITION_TO_") then
        if grounded and not staged then return end
        H.after(15, check_pad, "AP wait for landing")
        return
      end
      local hero = rivet.hero()
      if not hero or hero == 0 then return end
      local x,y,z = rivet.position(hero)
      if not x then return end
      local on_pad = math.abs(y-pad[2]) <= 0.7 and (x-pad[1])^2 + (z-pad[3])^2 <= 4
      if staged then
        -- Wait for the opening to replace the pad. Never replay a menu
        -- notification or restart while the saved checkpoint is the pad.
        if not placed and rivet.time() - staged.at < 8
            and (cp == staged.pad or (cp.name == target and cp.loaded and on_pad)) then
          H.after(5, check_pad, "AP wait for opening")
          return
        end
        if cp == staged.pad or cp.name ~= target or cp.loaded ~= true then
          A.trace("travel", "opening unconfirmed", target, cp.name)
          return
        end
        -- Epic can update the checkpoint ID while the landing sequence still
        -- owns the hero. Reloading there replays the ship descent. Only arm
        -- after a clear change in location, never a step away from the pad.
        if on_pad then
          trip = nil
          A.trace("travel", "opening loaded", target, "still on pad")
          item_notice("Still at the pad? Use Restart from Last Checkpoint.")
          return
        end
        if (x-pad[1])^2 + (z-pad[3])^2 < 10^2 then return end
        if not placed then
          placed = {cp=cp, hero=hero, x=x, z=z, loads=R.loads_seen}
          H.after(15, check_pad, "AP settle at opening")
          return
        end
        trip = nil
        if cp ~= placed.cp or hero ~= placed.hero or R.loads_seen ~= placed.loads
            or (x-placed.x)^2 + (z-placed.z)^2 > 1 or A.dl.deaths ~= staged.deaths
            or RANDO_CAMPAIGN_RT.mission_state(mission) ~= 2 then return end
        A.trace("travel", "opening loaded", target, "off pad")
        if restart_opening(s, h, cp, hero) then return end
        if not combat_hint then
          combat_hint = true
          item_notice("If enemies ignore you, use Restart from Last Checkpoint.")
        end
        return
      end
      if cp.name ~= m.dest or cp.loaded ~= true or (m.at and cp.frame and cp.frame < start) then return end
      -- The checkpoint loads while the ship is still in the air. Measure
      -- stable touchdown in seconds so lower frame rates don't add seconds.
      if not grounded and y > pad[2] + 0.7 then
        H.after(5, check_pad, "AP wait for touchdown")
        return
      end
      if not on_pad then return end
      if not grounded then
        grounded = {time=rivet.time(), cp=cp, hero=hero, loads=R.loads_seen, x=x, z=z}
      elseif grounded.loads ~= R.loads_seen or grounded.cp ~= cp or grounded.hero ~= hero
          or (x-grounded.x)^2+(z-grounded.z)^2 > 0.25^2 then
        return
      end
      local elapsed = rivet.time() - grounded.time
      if elapsed < PAD_SETTLE_SECONDS then
        H.after(3, check_pad, "AP settle on pad")
        return
      end
      if RANDO_CAMPAIGN_RT.mission_state(mission) ~= 2 then return end
      staged = {pad=cp, at=rivet.time(), deaths=A.dl.deaths}
      A.trace("travel", "resume", mission, target, string.format("%.2fs after touchdown", elapsed))
      if H.go(pid, target, d, false, "AP resume " .. objective) then
        H.after(5, check_pad, "AP verify resume")
      end
    end
    -- Menu flights first let the hub launch the visit. A /stuck repair is
    -- already in normal gameplay and can start sampling immediately.
    H.after(m.at and H.SETTLE + 1 or 1, check_pad, "AP resume opening")
    return target
  end

  if H and H.on_arrival and H.on_arrival ~= H.ap_arrival then
    -- On a profile load Epic can briefly enter NefCity, apply the save, then
    -- report the real planet. The hub treats that second hop as a story rift.
    -- Only arm on a title-screen restore. Epic already uses all 64 event
    -- callbacks, so don't add another SaveDataAppliedEvent subscription.
    local saved
    local after_restore = H.after_restore
    function H.after_restore(...)
      saved = nil
      local result = after_restore(...)
      local s, h = R.state, RANDO_SEED and RANDO_SEED.ap and H.state()
      local d = h and h.started and h.ap_city_away and h.phase == "away" and H.running()
      local city = d and h.obj.MIS_NEFCITY_01
      if d and d.kind == "planet" and s.current_planet == d.planet and not h.done.nefcity_1
          and city and city.s == 1 and city.o and not city.o:find("_SHIFT") and not city.o:find("_CINE") then
        local hero = rivet.scene_ready() and rivet.hero()
        if not hero or hero == 0 then
          saved = {state=s, run=s.run, hub=h, dest=d, city_objective=city.o}
        end
      end
      return result
    end

    local function restore_visit(pid, from)
      local p = saved
      saved = nil
      if not p or p.arrived or p.state ~= R.state or p.run ~= R.state.run or p.hub ~= H.state()
          or H.menu or H.expect or H.launch or request or not H.enabled() then return end
      local h, d, s = p.hub, p.dest, p.state
      if not p.city and pid == CITY and from == d.planet and h.current == d.id then
        p.city, saved = H.frame, p
        return
      end
      if not p.city or from ~= CITY or pid ~= d.planet or H.frame - p.city > 3600 then return end
      p.arrived, saved = true, p
      local mission = d.missions[1]
      local function matches()
        local obj, city = h.obj[mission], h.obj.MIS_NEFCITY_01
        if saved ~= p or s ~= R.state or s.run ~= p.run or h ~= H.state() or not A.ready()
            or not H.enabled() or R.loading or not rivet.scene_ready() or H.frame - p.city > 3600
            or H.menu or H.expect or H.return_at or H.ladder or H.launch or H.hero_job or request
            or h.current ~= "nefcity_1" or h.phase ~= "hub" or h.done.nefcity_1 or h.done[d.id]
            or not city or city.o ~= p.city_objective or city.s ~= 1
            or s.current_planet ~= pid or not s.access[pid] or H.playable_on(pid) ~= d
            or not obj or obj.s ~= 1 or H.waiting_goto(mission) then return false end
        local hero = rivet.hero()
        return hero and hero ~= 0 and (rivet.name(hero) or ""):lower() == d.hero
      end
      H.after(H.SETTLE, function()
        local D = RANDO_CAMPAIGN_RT
        if not (matches() and D and D.native_ok("query")) then return end
        D.mission_call("query", mission, function(r)
          if r.code ~= 11 or r.after ~= 2 or not matches() then return end
          saved = nil
          h.current, h.phase, h.ap_city_away = d.id, "away", true
          R.mark_changed()
          A.trace("travel", "restored visit after profile load", d.id)
        end)
      end, "AP verify restored visit")
    end

    local arrival = H.on_arrival
    function H.on_arrival(pid, from)
      trip, incident = nil, nil
      if saved then restore_visit(pid, from) end
      local m, s = H.menu, R.state
      local incoming = m and m.planet == pid and from ~= pid and A.ready() and H.enabled() and not H.expect
      local result = arrival(pid, from)
      if incoming and result and not H.menu and s == R.state then
        A.trace("travel", from, "->", pid, m.dest)
        resume_landing(m, s)
      end
      return result
    end
    H.ap_arrival = H.on_arrival
  end
  local function available()
    return A.ready() and H and H.enabled() and H.started() and not R.loading and rivet.scene_ready()
        and not (H.launch or H.expect or H.ladder or H.hero_job or H.return_at)
        and (not H.menu or rivet.time() - H.menu.at > H.MENU_WINDOW)
        and vendor_load ~= (R.loads_seen or 0) and not A.purchases[1]
  end
  -- Sample a few loaded enemy actors for comparison across reloads. A sample
  -- cannot prove that no enemies exist or that combat AI is running.
  local function enemy_sample(x,y,z)
    local found = {}
    for _, actor in ipairs(rivet.actors("\\enemy\\", 12)) do
      local a,b,c = rivet.position(actor)
      if a and (a-x)^2 + (b-y)^2 + (c-z)^2 <= 50^2 then
        found[#found+1] = string.format("%s %.1f %.1f %.1f", rivet.name(actor):sub(1,65), a,b,c)
        if #found == 3 then break end
      end
    end
    return #found > 0 and table.concat(found, ", ") or "none nearby in sample"
  end

  -- /stuck is local and read-only. Keep only the last reference in memory.
  -- A follow-up can request the same guarded landing check, never an arbitrary warp.
  function ap_stuck(seed, run, id)
    if not A.ready() or seed ~= RANDO_SEED.seed or R.state.run ~= run then return "game or slot changed" end
    if type(id) ~= "string" or #id ~= 8 or not id:match("^%x+$") then return "invalid reference" end
    local s, h = R.state, H.state()
    local pid, cp = s.current_planet, RANDO_TRAVEL.last_checkpoint or {}
    local d = h.current and H.dest(h.current)
    local lines = {"Rift Apart stuck " .. id, A.describe({bridge=A.VERSION, run=run, frame=H.frame,
      planet=pid, access=not not s.access[pid], visit=h.current, phase=h.phase,
      done=d and not not h.done[d.id], checked=not not s.collected["planet:" .. tostring(pid)],
      loading=not not R.loading, ready=rivet.scene_ready(), travelling=not not (H.launch or H.expect or request)}),
      "checkpoint " .. A.describe(cp)}
    local hero = not R.loading and rivet.scene_ready() and rivet.hero()
    local x,y,z
    if hero and hero ~= 0 then x,y,z = rivet.position(hero) end
    lines[#lines+1] = x and string.format("position %.3f %.3f %.3f", x,y,z) or "position unavailable"
    if x then
      local ok, enemies = pcall(enemy_sample, x,y,z)
      lines[#lines+1] = A.describe({hero=rivet.name(hero), deaths=A.dl.deaths,
        enemy_shuffle=RANDO_ENEMY and RANDO_ENEMY.enabled(), enemy_sample=ok and enemies or "unavailable"})
    end
    for _, mission in ipairs(d and d.missions or {}) do
      local o = h.obj[mission] or {}
      lines[#lines+1] = A.describe({mission=mission, cached_state=RANDO_CAMPAIGN_RT.mission_state(mission),
          objective=o.o, state=o.s, opening=o.o and resume_point(d, o.o)})
    end
    for i = #A.notes, 1, -1 do
      local line = A.notes[i]
      if line:find("] travel ", 1, true) or line:find("] ship ", 1, true) or line:find("] death ", 1, true) then
        lines[#lines+1] = line:sub(1, 175)
        if #lines >= 13 then break end
      end
    end
    local obj = d and h.obj[d.missions[1]]
    incident = {id=id, seed=seed, state=s, run=run, load=R.loads_seen, cp=cp, planet=pid, visit=h.current,
      objective=obj and obj.o, at=rivet.time(), x=x, y=y, z=z, text=table.concat(lines, "\n")}
    return incident.text
  end
  function ap_stuck_info(id, resume)
    local r = incident
    if not r or r.id ~= id then return "No matching live report." end
    if not resume then return r.text end
    local s, h = R.state, H.state()
    if not available() or request or H.menu or r.seed ~= RANDO_SEED.seed or r.state ~= s
        or s.run ~= r.run or s.current_planet ~= r.planet or R.loads_seen ~= r.load
        or h.current ~= r.visit or RANDO_TRAVEL.last_checkpoint ~= r.cp or rivet.time()-r.at > 300 then
      return "Scene changed or report expired. Run /stuck again."
    end
    local d = r.visit and H.dest(r.visit)
    local mission = d and d.missions[1]
    local obj = h.obj[mission]
    local pad = pads[r.cp.name]
    if not (pad and r.x and d and not h.done[d.id] and h.phase == "away" and r.cp.planet == r.planet
        and not s.collected["planet:" .. r.planet] and obj and obj.o == r.objective and obj.s == 1
        and not (s.ap_objectives or {})[mission .. "/" .. obj.o]
        and RANDO_CAMPAIGN_RT.mission_state(mission) == 2) then return "No verified opening to resume." end
    local hero = rivet.hero()
    if not hero or hero == 0 then return "Wait for gameplay." end
    local x,y,z = rivet.position(hero)
    if not x or (x-r.x)^2+(y-r.y)^2+(z-r.z)^2 > 1 or math.abs(y-pad[2]) > 0.7
        or (x-pad[1])^2+(z-pad[3])^2 > 4 then return "Hero moved or outside the pad." end
    local target = resume_landing({planet=r.planet, dest=r.cp.name}, s)
    if not target then return "No verified opening to resume." end
    incident = nil
    return "Queued landing check for " .. target
  end
  local function visit()
    if not available() then return end
    local h, s = H.state(), R.state
    if not (s.access and s.access[s.current_planet]) then return end
    if s.current_planet == CITY and not h.done.nefcity_1 and (request or h.current == "nefcity_1") then
      return "ship"
    elseif h.current == "scarstu_1" and not h.done.scarstu_1 and s.current_planet == "scarstu" then
      local obj = h.obj.MIS_ZURK_01_VISIT_01
      if obj and obj.s == 1 and obj.o == POST then return "pub" end
    end
  end

  function ap_ship(seed, run)
    if not A.ready() or seed ~= RANDO_SEED.seed or run ~= R.state.run then return "Wrong slot or run." end
    if not available() then return "Wait for normal gameplay after the parade, outside menus or travel." end
    if request or A.frames < warp_until then return "Already travelling to the ship." end
    local h, s = H.state(), R.state
    local d = H.running()
    local cp = RANDO_TRAVEL and (RANDO_TRAVEL.last_checkpoint or {}).name
    local stranded = missed_return and missed_return.state == s and missed_return.run == run
        and missed_return.planet == s.current_planet and not s.access[s.current_planet]
    if not (s.access and s.access[CITY] and s.current_planet and rivet.hero() and rivet.hero() ~= 0)
        or (cp and cp:find("^CHK_TRANSITION_TO_"))
        or h.phase == "done" or (d and (d.kind == "intro" or d.kind == "finale"
          or (d.planet ~= s.current_planet and not stranded))) then
      return "The ship is unavailable during a story transition or the finale."
    end
    -- A refused story trip has no active hub visit to check below.
    if not d and s.current_planet == "sargasso" and cp == SARG_INTRO then
      return "Wait for the current story scene to finish."
    end
    for _, m in ipairs(d and d.missions or {}) do
      local obj = h.obj[m]
      if obj and obj.s == 1 and obj.o and obj.o ~= POST and (obj.o:find("_CINE") or obj.o:find("_SHIFT")
          or obj.o == "OBJ_SARG_01_GO_TO_SARGASSO" or obj.o == "OBJ_SARG_01_START") then
        return "Wait for the current story scene to finish."
      end
    end
    if not h.done.nefcity_1 and not (rivet.script_node and rivet.script_nodes and rivet.signal) then
      return "Update rivet_hook for ship support."
    end
    local returning = s.current_planet ~= CITY
    local ok, why = H.go(CITY, PAD, nil, false, "AP /ship")
    if not ok then return "Ship warp failed: " .. tostring(why) end
    missed_return = nil
    if not h.done.nefcity_1 and returning then h.ap_city_away = true; R.mark_changed() end
    request = {state=s, run=run, returning=returning, after=A.frames + 90, expires=A.frames + 2400}
    seen = nil
    warp_until = A.frames + 300
    return "Going to the city ship. Jump at the prompt to enter the cockpit."
  end

  local function node(id, class, inputs)
    local n = rivet.script_node(id, inputs or false)
    if n and n.component == id and n.class == class then return n end
  end
  local function follow(n, class, output, input)
    for _, edge in ipairs(n and n.outputs or {}) do
      if edge.to and edge.to.class == class and (not output or edge.plug_name == output)
          and (not input or edge.to_plug_name == input) then
        local dest = node(edge.to.component, class)
        if dest and dest.zone == n.zone then return dest end
      end
    end
  end
  local function actor(n, name, plug, expected)
    for _, v in ipairs(n and n.vars or {}) do
      if v.type == "actors" and (not plug or v.plug_name == plug) then
        for _, a in ipairs(v.value or {}) do
          -- Unrelated volumes can refer to actors unloaded by a planet transition.
          if not expected or a == expected then
            local ok, actual = pcall(rivet.name, a)
            if ok and actual == name then return a end
          end
        end
      end
    end
  end
  local function has(n, text)
    for _, v in ipairs(n and n.vars or {}) do if v.value == text then return true end end
  end
  local function ship_group(id)
    local check = node(id, "CheckPlanetaryTravelAction")
    local group = follow(check, "ActorControlAction", nil, "Activate")
    local ship = actor(group, "veh_escape_ship")
    local trigger = actor(group, "CINE_TRIGGER_JUMP_IN")
    local menu = actor(group, "gbl_gp_PlanetMenuRTT_01")
    local prompt = actor(group, "simplepromptvolume")
    if ship and trigger and menu and prompt then
      return {check=id, group=group.component, ship=ship, trigger=trigger, menu=menu, prompt=prompt}
    end
  end
  local function same_pad(a, b)
    return a and b and a.group == b.group and a.trigger == b.trigger and a.menu == b.menu
        and a.ship == b.ship and a.prompt == b.prompt
  end
  local function boarding(id, pad)
    local enter = node(id, "OnEnterVolumeAction")
    if not actor(enter, "CINE_TRIGGER_JUMP_IN", nil, pad.trigger) then return end
    local gate = follow(enter, "CheckObjectiveStateAction")
    if not (has(gate, "MIS_INTRO") and has(gate, "OBJ_INTRO_PASSIVE_SHIFT")) then return end
    local board = follow(gate, "PassThruAction", "Complete", "In")
    local menu = follow(board, "UIViewRTTLoadAction")
    if actor(menu, "gbl_gp_PlanetMenuRTT_01") == pad.menu then return board.component end
  end
  -- Large scenes can exhaust the frame budget before Lua finds any nodes.
  -- Ask the client for candidates via the pipe. Every group, trigger and
  -- connection still has to pass the live checks above before it can fire.
  local function need_scan(t)
    if not t.scan and A.frames >= (t.ask_after or 0) then t.scan = A.frames end
  end
  function A.ship_scan()
    return seen and seen.scan or ""
  end
  function ap_ship_nodes(seed, run, ticket, checks, volumes)
    local t = seen
    if not t or t.mode ~= "ship" or not t.scan or t.scan ~= ticket
        or not A.ready() or seed ~= RANDO_SEED.seed or t.state ~= R.state or R.state.run ~= run
        or t.load ~= R.loads_seen or visit() ~= "ship" or t.hero ~= rivet.hero() then return "stale" end
    t.scan, t.ask_after = nil, A.frames + 90
    local function entries(list, limit)
      if type(list) ~= "table" or #list < 1 or #list > limit then return end
      local result = {}
      for i, id in ipairs(list) do
        if math.type(id) ~= "integer" or id <= 0 then return end
        result[i] = {component=id}
      end
      return result
    end
    local groups, triggers = entries(checks, 8), entries(volumes, 512)
    -- The actor group can stream in before any boarding volumes.
    if not groups or (not triggers and not (request and type(volumes) == "table" and #volumes == 0)) then
      return "incomplete"
    end
    t.groups, t.entries, t.index, t.pad, t.next_scan = groups, triggers, nil, nil, 0
    A.trace("ship", "client scan", #groups, triggers and #triggers or 0)
    return "ok"
  end
  local function find_pad(t)
    if not t.pad then
      local groups = t.groups or rivet.script_nodes("CheckPlanetaryTravelAction", 8)
      t.groups = nil
      for _, entry in ipairs(groups) do
        local pad = ship_group(entry.component)
        if pad then t.pad = pad; break end
      end
      if not t.pad then need_scan(t); t.next_scan = A.frames + 10; return end
    end
    return t.pad
  end
  local function find_entry(t)
    -- OnEnterVolumeAction has hundreds of instances. Read a small slice per frame.
    local entries = t.entries or rivet.script_nodes("OnEnterVolumeAction", 512)
    t.entries = entries
    local first = t.index or 1
    for i = first, math.min(first + 9, #entries) do
      local id = entries[i].component
      if boarding(id, t.pad) then
        t.enter, t.entries, t.scan = id, nil, nil
        return true
      end
    end
    t.index = first + 10
    if t.index > #entries then
      -- The city can replace the trigger while the pad streams in. A new
      -- scan must reacquire the group as well as its boarding volumes.
      t.index, t.entries, t.pad = nil, nil, nil
      need_scan(t)
      t.next_scan = A.frames + (t.active_pad and 10 or 90)
    end
  end

  -- On Epic the native menu lists Sargasso at Available. Let the hub start it on
  -- selection. Only undo an unstarted offer created here, never a vanilla mission.
  local function sargasso_offer(t)
    local s, h, D = R.state, H.state(), RANDO_CAMPAIGN_RT
    local mission = "MIS_SARG_01_FIRST_VISIT"
    local want = not not s.access.sargasso
    if h.obj[mission] then
      if h.ap_sargasso_offer then h.ap_sargasso_offer = nil; R.mark_changed() end
      return
    end
    if h.done.nefcity_1 or h.done.sargasso_1 or t.offering or t.offered == want
        or A.frames < (t.offer_retry or 0) then return end
    if not want and not h.ap_sargasso_offer then t.offered = false; return end
    if want then
      local d = H.playable_on("sargasso")
      if not d or d.id ~= "sargasso_1" or d.missions[1] ~= mission then return end
    end
    if not (D and D.native_ok("query") and D.native_ok("set_state")) then return end
    local function current()
      return t == seen and s == R.state and h == H.state() and available()
          and s.current_planet == CITY and h.current == "nefcity_1" and not h.done.nefcity_1
          and not h.done.sargasso_1 and not h.obj[mission] and (not not s.access.sargasso) == want
    end
    t.offering, t.offer_retry = true, A.frames + 120
    D.mission_call("query", mission, function(r)
      t.offering = nil
      if r.code ~= 11 or not current() then return end
      local from, to = want and 0 or 1, want and 1 or 0
      if r.after ~= from then
        t.offered = want
        if h.ap_sargasso_offer and r.after ~= 1 then h.ap_sargasso_offer = nil; R.mark_changed() end
        return
      end
      if not want and not h.ap_sargasso_offer then return end
      t.offering = true
      D.mission_call("set_state", mission, function(result)
        t.offering = nil
        if result.code ~= 11 or result.before ~= from or result.after ~= to or s ~= R.state then return end
        h.ap_sargasso_offer = want or nil
        t.offered, t.offer_retry = want, nil
        R.mark_changed()
        A.trace("ship", "Sargasso offer", from, to)
      end, to)
    end)
  end

  local function ship_tick(t, x, y, z)
    local p = find_pad(t)
    if not p then return end
    local needs_jump = not (R.state.ap_objectives or {})["MIS_INTRO/OBJ_INTRO_PASSIVE_SHIFT"]
    -- During a warp, show the ship as soon as the group is verified. A normal
    -- walk-up still checks the full jump path before changing the scene.
    if needs_jump and not t.enter and not request and not t.active_pad and not find_entry(t) then return end
    local tx, ty, tz = rivet.position(p.trigger)
    local _, base = rivet.position(p.ship)
    if not tx or not base or math.abs(ty - base - 2) > 0.35 then seen = nil; return end
    local dist = (x - tx)^2 + (z - tz)^2
    local dy = y - base
    if dist > 225 or math.abs(dy) > 5 then t.ground = nil; return end
    if not same_pad(t.active_pad, p) then
      if not same_pad(ship_group(p.check), p) or rivet.signal(p.group, "Activate") == false then
        seen = nil
        return
      end
      local returning = request and request.returning
      t.active_pad, t.ground, request = p, nil, nil
      H.state().ap_city_away = true
      R.mark_changed()
      A.trace("ship", "activated city ship")
      -- The pad is beyond the bolt crank. Visiting the vendor from here
      -- cannot start the Bazaar scene until the player backtracks.
      local city = H.state().obj.MIS_NEFCITY_01
      if city and city.s == 1 and city.o == "OBJ_NEFCITY_START"
          and not (R.state.ap_objectives or {})["MIS_NEFCITY_01/OBJ_NEFCITY_START"] then
        item_notice("Turn the bolt crank before visiting Ms. Zurkon.")
      end
      -- A native checkpoint restart restored combat after a Scarstu return.
      -- Never force a restart at the pad or assume a quiet scene is broken.
      if returning and not combat_hint then
        combat_hint = true
        item_notice("If enemies ignore you, pause and choose Restart Last Checkpoint.")
      end
    end
    -- A level flag alone cannot put Scarstu on the native menu. Only prime this first visit
    -- when the player approaches the pad with the coordinates. Leave the city story active.
    if not t.primed and R.state.access.scarstu and A.frames >= (t.prime_after or 0) then
      local d = H.playable_on("scarstu")
      if d and d.id == "scarstu_1" then
        t.primed = true
        H.prime_one(d, "AP early ship", function(ok, why)
          t.primed, t.prime_after = ok, A.frames + 300
          A.trace("ship", "Scarstu", why)
        end)
      end
    end
    sargasso_offer(t)
    -- The skipped parade leaves this one objective incomplete. A normal landing needs no
    -- input shim. Require a grounded approach and a new jump for each cockpit entry.
    if not needs_jump then t.scan, t.ground = nil, nil; return end
    if not t.enter and not find_entry(t) then return end
    if dist > 9 or dy < -0.2 or dy > 2.6 then t.ground = nil; return end
    if dy < 0.28 then t.ground = A.frames; return end
    if not t.ground or A.frames - t.ground > 90 or dy < 1.1 or dist > 5 or A.frames < (t.cool or 0) then return end
    t.ground, t.cool = nil, A.frames + 120
    local board = same_pad(ship_group(p.check), p) and boarding(t.enter, p)
    if not board then seen = nil; return end
    if rivet.signal(board, "In") ~= false then A.trace("ship", "jump opened native cockpit") end
  end

  local function open_door(t)
    -- Epic truncates reverse edges under load, sometimes returning only the two Stop
    -- inputs. Follow the setter's outgoing edge instead. Bound the work per frame.
    local entries = t.entries or rivet.script_nodes("SetActorAction", 256)
    local first = t.index or 1
    for i = first, math.min(first + 9, #entries) do
      local set = node(entries[i].component, "SetActorAction")
      if set and #(set.outputs or {}) == 1 and actor(set, "weapons check door_open", "Value")
          and actor(set, "weapons check door_closed") then
        local mover = follow(set, "SimpleMoverAction")
        local door = actor(mover, "weapons check door", "Start")
        if door then
          t.entries, t.index = nil, nil
          local dx, dy, dz = rivet.position(door)
          if not dx or math.abs(dx-14) > 0.3 or math.abs(dy-513) > 0.3 or math.abs(dz-3.5) > 0.3 then return end
          if rivet.signal(set.component, "In") ~= false then A.trace("pub", "opened weapons check door") end
          return
        end
      end
    end
    t.entries, t.index = nil, nil
    if first + 10 <= #entries then
      t.entries, t.index, t.next_scan = entries, first + 10, A.frames + 1
    end
  end
  local function landed_at_pad()
    if (RANDO_TRAVEL.last_checkpoint or {}).name == PAD then return true end
    -- A second warp to the same checkpoint after script reload may not emit a
    -- checkpoint event. Require the actual spawn point and still validate the ship.
    local hero = rivet.hero()
    if not hero or hero == 0 then return false end
    local x, y, z = rivet.position(hero)
    return x and (x+99.183)^2 + (y-24.097)^2 + (z+161.641)^2 < 0.25
  end
  local function step()
    if request then
      if R.state ~= request.state or R.state.run ~= request.run or not A.ready() or A.frames > request.expires then
        if R.state == request.state and A.frames > request.expires then item_notice("Ship warp timed out. Try /ship again.") end
        request, seen = nil, nil
      elseif R.loading or not available() or R.state.current_planet ~= CITY or A.frames < request.after
          or not RANDO_TRAVEL or not landed_at_pad() then
        seen = nil
        return
      elseif H.state().done.nefcity_1 then
        -- The story owns this ship and its boarding trigger, even if the city
        -- finished while we were travelling. Never activate or board it here.
        request, seen = nil, nil
        return
      end
    end
    local mode = visit()
    if not mode then seen = nil; return end
    local hero = rivet.hero()
    if not hero or hero == 0 then seen = nil; return end
    if not seen or seen.mode ~= mode or seen.state ~= R.state or seen.load ~= R.loads_seen or seen.hero ~= hero then
      seen = {mode=mode, state=R.state, load=R.loads_seen, hero=hero, next_scan=0}
    end
    if A.frames < seen.next_scan then return end
    local x,y,z = rivet.position(hero)
    if not x then return end
    if mode == "pub" then
      -- The inside of the pub is on the negative-Z side. Never open the door on the way in.
      seen.next_scan = A.frames + 10
      if z < 3.5 and (x-14)^2 + (y-513)^2 + (z-3.5)^2 < 12 then
        seen.next_scan = A.frames + 60
        open_door(seen)
      else
        seen.entries, seen.index = nil, nil
      end
    elseif math.abs(x+104) < 20 and math.abs(y-24) < 8 and math.abs(z+159) < 20 then
      ship_tick(seen, x, y, z)
    else
      seen.next_scan = A.frames + 12
      seen.ground = nil
    end
  end
  function A.travel_frame()
    if A.frames < retry or (not seen and A.frames % 10 ~= 0) then return end
    local ok, err = pcall(step)
    if not ok then
      seen, retry = nil, A.frames + 120
      A.trace("travel", "waiting for scene", err)
    end
  end
end

function A.tick()
  local ok_boots, boots_err = pcall(A.guard_arena_boots)
  if not ok_boots then A.boot_guard = tostring(boots_err) end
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
end
pcall(rivet.on_frame, function()
  A.frames = A.frames + 1
  if A.caps.pending then
    local ok, err = pcall(A.check_xp_awards)
    if not ok then A.caps.error = tostring(err) end
  end
  A.travel_frame()
  -- Stagger the cockpit scan away from shop, XP and economy work.
  if A.frames % 10 == 3 then
    local ok, err = pcall(A.refresh_planet_menu)
    if not ok then A.menu_status = tostring(err) end
  end
  if notices[1] then pcall(show_notice) end
  if A.purchases[1] then handle_purchase() end
  if A.options.require_omniglove == true then
    local ok, err = pcall(A.check_story_glove)
    if not ok then A.trace("Omniglove guard error", tostring(err)) end
  end
  if A.frames % 5 == 0 then
    local ok, err = pcall(A.refresh_shop_locks)
    if not ok then A.lock_error = err end
  end
  if A.frames % A.CAP_EVERY == 0 then A.tick() end
  if A.econ.batch or A.frames % A.ECONOMY_EVERY == 0 then
    local ok, err = pcall(A.apply_economy)
    if not ok then A.econ.error = tostring(err) end
  end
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
  -- A removed weapon can leave ammo in a placeholder after a hero swap. RatchetRA's
  -- census calls that held even when GameEquipInventory is empty. Only discount a
  -- verified placeholder for a recorded removal. Never change the weapon record.
  local function removed_slot(w)
    local O = RANDO_OMEGA
    local rec = O.inv and O.inv.hero_owned and O.inv.records[w]
    if not rec or not O.ID_OF[w] then return false end
    local xp = O.REL.xp
    local b = O.read(rec.id_at, xp + 4)
    return #b == xp + 4 and O.hex64(b, 1) == O.ID_OF[w] and O.slot_of(b) >= O.EMPTY_SLOT_FROM
        and b[xp+1] == 0 and b[xp+2] == 0 and b[xp+3] == 0 and b[xp+4] == 0
  end
  local function observed(s, key, it)
    if it.category == "coordinates" then return s.access[it.planet] and "open" or "absent" end
    local w = key:match("^weapon:(.+)")
    if w and ((s.omega or {})[w] or s.inventory["omega:" .. w]) then return "omega" end
    local status = ((s.real or {})[key] or {}).status
    local held = RANDO_OMEGA and RANDO_OMEGA.held
    if w and type(held) == "table" and held[w] and status ~= "sent" then
      local ok, placeholder = false, false
      if not status and (s.ap_removed or {})[key] and not entitled(s, key) then
        ok, placeholder = pcall(removed_slot, w)
      end
      if not (ok and placeholder) then return "observed" end
    end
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
      if job.story_glove then
        A.trace("Omniglove removal unconfirmed", tostring(err))
        item_notice("Omniglove removal unconfirmed. Check /audit.")
        return
      end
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
    if job.story_glove then
      A.trace("Omniglove story removal dispatched", job.req)
      item_notice("Find Omniglove in Archipelago for Dash and wall panels. Use /ship to leave.")
      R.mark_changed()
      return
    end
    -- The held-weapon scan can lag behind the helper. A stale observation
    -- must not grant a vendor location after a manual removal.
    s.ap_manual = s.ap_manual or {}
    s.ap_manual[key] = it.category == "weapon" and "removed" or nil
    A.repair_result = "removal dispatched for " .. key .. ". Verify in game."
    R.history("local repair: " .. A.repair_result)
    R.mark_changed()
  end

  -- The Phantom's upgrade is gdgt_versaglove_item. Swingshot and Rift Tether
  -- are separate starting items. React only to a fresh native grant, never to
  -- saved observation flags. Recheck ownership on the game thread before APR1.
  local watch_glove
  function A.check_story_glove()
    local e, s = A.glove_event, R.state
    A.glove_event = nil
    if not A.ready() or not R.restored or R.loading or s.current_planet ~= "nefarious_city"
        or s.inventory.omniglove or (s.ap_manual or {}).omniglove or (s.real or {}).omniglove then
      watch_glove = nil
      return
    end
    -- The runtime sets gadgets_seen on its own native event. Only react to
    -- absent -> present in the same loaded city scene, never a restored flag.
    if not (s.gadgets_seen or {}).omniglove then
      if not watch_glove or watch_glove.state ~= s or watch_glove.run ~= s.run
          or watch_glove.load ~= R.loads_seen then
        watch_glove = {state=s, run=s.run, load=R.loads_seen}
      end
      return
    end
    if not e then
      if not watch_glove then return end
      e, watch_glove = watch_glove, nil
      e.hero, e.frame = rivet.hero(), A.frames
    end
    if s ~= e.state or s.run ~= e.run or e.load ~= R.loads_seen or e.hero ~= rivet.hero() then return end
    local obj = RANDO_HUB and RANDO_HUB.state().obj.MIS_NEFCITY_01
    if not obj or obj.s ~= 1 or (obj.o ~= "OBJ_NEFCITY_SKIDD_GETGLOVE"
        and obj.o ~= "OBJ_NEFCITY_SKIDD_GETGLOVE_COMPLETE") then return end
    local why = ready() or blocked("remove", "omniglove")
    if why then
      if A.frames - e.frame < 120 then A.glove_event = e; return end
      A.trace("Omniglove story removal skipped", why)
      item_notice("Could not remove the story Omniglove. Check /audit.")
      return
    end
    A.purchases[1] = {manual=true, story_glove=true, state=s, key="omniglove", load=e.load, hero=e.hero}
    handle_purchase()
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
    "receipt_ack=1",
    "received=" .. tostring(S and S.ap_received or 0),
    "checked=" .. tostring(S and (count(S.collected) + count(S.ap_levels) + count(S.ap_shop)
                                 + count(S.ap_objective_checks) + count(S.ap_arena_wins)) or 0),
    "complete=" .. ((S and S.campaign_complete) and "1" or "0"),
    "bolts=" .. tostring(S and R.bolts_collected() or 0),
    "restored=" .. (R.restored and "1" or "0"),
    "run=" .. tostring(S and S.run or 0),
    "boot=" .. tostring(R.boot),
    "revision=" .. tostring(R.version),
    "econ=" .. A.economy_state(),
    "caps=" .. A.caps_state(),
    "glove=" .. (A.options.require_omniglove == true and "on" or "off"),
    "robot_disguise=" .. (RANDO_SEED and RANDO_SEED.ap and RANDO_SEED.ap.robot_disguise and "on" or "off"),
    "levels=" .. tostring(S and count(S.ap_levels) or 0),
    "debug=" .. (A.debug and "on" or "off"),
    "shop=" .. tostring(S and count(S.ap_shop) or 0),
    "shop_owned=" .. tostring(A.owned_sent),
    "shop_helper=" .. (A.shop_channel() and "ready" or "missing"),
    "ship_scan=" .. tostring(A.ship_scan()),
    "repairs=1",
    "independent_checks=" .. (independent() and "on" or "off"),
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
  if A.delivery_error and A.delivery_error.state == S then
    fields[#fields + 1] = "delivery_error=" .. A.delivery_error.message
  end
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

-- Older protocol-4 callers omit the identity. A current client supplies
-- the identity from its poll so a queued call cannot cross a New Game.
local function same_run(seed, run, boot)
  return seed == nil or (A.state_name() == "ready" and RANDO_SEED.seed == seed
      and (R.state.run or 0) == run and tostring(R.boot) == boot)
end

-- the locations checked so far: "<total>|key,key,..." (a page of up to 150 keys, sorted)
A.PAGE = 150
function ap_checks(page, seed, run, boot, revision)
  if not same_run(seed, run, boot) then return "wait" end
  -- A different save can have exactly as many checks as the previous one.
  if revision and (tonumber(page) or 1) > 1 and tonumber(revision) ~= R.version then return "wait" end
  local S = R.state
  if not (RANDO_SEED and RANDO_SEED.ap and S) then return "0|" end
  local keys = {}
  for lid in pairs(S.collected) do keys[#keys + 1] = lid end
  for lid in pairs(S.ap_levels or {}) do keys[#keys + 1] = lid end
  for lid in pairs(S.ap_shop or {}) do keys[#keys + 1] = lid end
  for lid in pairs(S.ap_objective_checks or {}) do keys[#keys + 1] = lid end
  for i = 1, count(S.ap_arena_wins) do keys[#keys + 1] = "arena:" .. i end
  table.sort(keys)
  page = math.max(1, math.tointeger(page) or 1)
  local out = {}
  for i = (page - 1) * A.PAGE + 1, math.min(#keys, page * A.PAGE) do out[#out + 1] = keys[i] end
  return tostring(#keys) .. "|" .. table.concat(out, ",")
end

-- /story requests one fresh native query per registered mission, then polls for the
-- result. Do not feed the answers back into on_mission_state or write to the save.
do
  local scan
  function ap_story(seed, run, begin)
    local S, D = R.state, RANDO_CAMPAIGN_RT
    if A.state_name() ~= "ready" or seed ~= RANDO_SEED.seed or run ~= (S.run or 0) then
      return "game or slot changed"
    end
    if R.loading or not rivet.scene_ready() then return "wait for gameplay" end
    if begin then
      if not D or not next(story) then return "missing RatchetRA campaign scripts" end
      local ok, why = D.native_ok("query")
      if not ok then return why or "mission queries unavailable" end
      if D.native.cur or #D.native.queue > 0 then return "mission helper busy" end
      local job = {state = S, load = R.loads_seen}
      scan = job
      local names = GEN.sorted_keys(story)
      if independent() then
        for _, m in ipairs(GEN.sorted_keys(A.SIDE_MISSIONS)) do names[#names + 1] = m end
      end
      D.refresh(names, function(answers)
        local states = {}
        for _, m in ipairs(names) do
          local r = answers[m]
          local state = r and r.code == 11 and r.after or "?"
          states[#states + 1] = m .. "=" .. tostring(state)
          local step = independent() and A.STORY_STEPS[m]
          if step then
            states[#states + 1] = step.objective .. "=" .. ((S.ap_story_steps or {})[step.key] or "open")
          end
        end
        job.result = table.concat(states, ",")
      end)
    end
    if not scan or scan.state ~= S or scan.load ~= R.loads_seen then return "scene changed" end
    if not scan.result then return "pending" end
    local keys = {}
    for lid in pairs(S.collected) do
      local loc = DB.locations[lid]
      if loc and (loc.kind == "planet" or loc.kind == "story"
          or (independent() and loc.kind == "side")) then keys[#keys + 1] = lid end
    end
    table.sort(keys)
    local result = "ok|" .. scan.result .. "|" .. table.concat(keys, ",")
    scan = nil
    return result
  end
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
-- given are skipped. A gap or rejection stops the batch at the last accepted receipt.
function ap_receive(first, list, seed, run, boot)
  local S = R.state
  -- A same-slot reward can arrive before the next game frame. Finish the
  -- purchase before accepting it so the real delivery is never taken away.
  if A.state_name() ~= "ready" or not same_run(seed, run, boot) or A.purchases[1] then return "wait" end
  S.ap_received = S.ap_received or 0
  first = math.tointeger(first) or 1
  for i, entry in ipairs(list or {}) do
    local index = first + i - 1
    if index == S.ap_received + 1 then
      local accepted, reason = A.deliver(entry[1], entry[2], index, entry[3])
      if not accepted then
        local message = ("Item " .. index .. " (" .. tostring(entry[1]) .. "): " .. tostring(reason)):gsub("[;=\r\n]", " ")
        local previous = A.delivery_error
        if not previous or previous.state ~= S or previous.message ~= message then
          A.delivery_error = {state=S, message=message}
          log("Delivery paused:", message)
          R.say("Archipelago delivery paused. Check the client.", {type="corner", duration=5})
        end
        break
      end
      A.delivery_error = nil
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
    add("  cockpit filter: %s", A.menu_status)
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
      add("  story objective checks %d, distinct Battleplex wins %d/15 (%s)", count(S.ap_objective_checks),
          count(S.ap_arena_wins), table.concat(GEN.sorted_keys(S.ap_arena_wins or {}), ", "))
      add("  Scarstu boots guard %s, pickups withheld this session %d", A.boot_guard, A.boots_held or 0)
      if RANDO_SEED and RANDO_SEED.ap and RANDO_SEED.ap.robot_disguise then
        for _, part in ipairs(disguise_parts) do
          local key, lid = "armor:"..part, "source:"..part
          local source = (S.armor_sources or {})[key]
          if not source and S.collected[lid] and (S.armor_found or {})[key] then source = "inventory poll" end
          add("  %s - pod checked %s, AP received %s, pickup %s", DB.items[key].name,
              yes(S.collected[lid]), yes(S.inventory[key]), source or "unseen")
        end
      end
      if (S.armor_found or {})["armor:pirate_legs"] and S.collected["source:pirate_legs"]
          and not S.inventory["armor:pirate_legs"] then
        add("  Robot Pirate Boots observed in game without an AP delivery (A1 armor reward)")
      end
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
    add("  XP corrections delayed by inventory scans this session: %d", A.caps.missed or 0)
    add("  Event callback slots saved by sharing: %d", A.shared_events)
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
