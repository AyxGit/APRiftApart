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
-- The client talks to this file through rivet_hook's pipe bridge ([bridge] enabled = true in rivet.toml) with
-- script.exec. Every function the client calls starts with ap_ and returns a string.

AP_BRIDGE = AP_BRIDGE or {}
local A = AP_BRIDGE
A.VERSION = "0.1.0"
A.PROTOCOL = 1
A.WRITTEN_FOR_KIT = "10.0.39"       -- RatchetRA v0.75

local function log(...) pcall(rivet.log, "[ap]", ...) end
A.log = log

local R, DB, GEN = RANDO, RANDO_DATA, RANDO_GEN
if not (R and DB and GEN and R.collect and R.grant and GEN.generate and rando_use_seed) then
  log("RatchetRA's scripts are not loaded: the Archipelago bridge is off")
  function ap_status() return "protocol=1;state=no_ratchetra" end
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
  if DB.items[key] then
    R.grant(key, false, prefix)
    return true
  end
  log("RANDO-ERROR item " .. index .. " is unknown to this RatchetRA version: " .. tostring(key))
  R.say(prefix .. "an item this RatchetRA version does not know (" .. tostring(key) .. ")", { type = "corner", duration = 5 })
  return false
end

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

-- protocol=1;bridge=..;state=..;seed=..;received=..;checked=..;complete=0|1;bolts=..;restored=0|1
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
    "checked=" .. tostring(S and count(S.collected) or 0),
    "complete=" .. ((S and S.campaign_complete) and "1" or "0"),
    "bolts=" .. tostring(S and R.bolts_collected() or 0),
    "restored=" .. (R.restored and "1" or "0"),
    "run=" .. tostring(S and S.run or 0),
  }
  if A.gen_error then fields[#fields + 1] = "error=" .. A.gen_error:gsub("[;=]", ",") end
  return table.concat(fields, ";")
end

-- the client names the seed of its slot and passes the slot's options (a table)
function ap_set_seed(text, options)
  if type(text) ~= "string" or text:sub(1, 3) ~= "ap-" then return "bad seed" end
  if type(options) == "table" then A.options = options end
  if RANDO_SEED then
    A.seed_text = text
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
