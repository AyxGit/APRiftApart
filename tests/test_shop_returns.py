"""APW1 shop transactions with the real RatchetRA scripts and a fake helper."""
from pathlib import Path
import re

import pytest

from test_lua_bridge import (ENFORCER_CONFIG, Game, PROGRESSIVE, RATCHETRA, SHOP,
                             checks, receive, started, status)

pytestmark = pytest.mark.skipif(RATCHETRA is None, reason="set RATCHETRA_DIR")

# The separate AP mailbox is modeled byte for byte. Updating the request
# number publishes a removal. The next game frame acknowledges it.
MOCK = """
local H, g = HARNESS, RANDO_REAL
local address = 0x12340000
H.mail = {}
H.purchase_requests = 0
H.requested = {}
g.native = {addr=address, status=1, version=7, seq=0, next_probe=100000}
-- The stock probe reads its own v7 mailbox, which isn't part of this mock.
g.native_probe = function() return true end
g.lookup_config = function(_,done) done(nil, "no vendor fixture") end
g.u32_at = function(a)
  local p = a-address
  if p==0x138 then return 0x31575041 end
  return H.mail[p] or 0
end
rivet.write = function(text, data)
  local off = tonumber(text,16)-address
  assert(off == 0x13c or off == 0x148 or off == 0x14c or off == 0x150)
  local val,shift=0,0
  for hex in data:gmatch("%x%x") do
    val=val | (tonumber(hex,16) << shift)
    shift=shift+8
  end
  H.mail[off]=val
  if off==0x13c and val~=(H.mail[0x140] or 0) then
    assert(H.mail[0x148]==1)
    H.purchase_requests=H.purchase_requests+1
    table.insert(H.requested,string.format("%016X",H.mail[0x150]))
  end
end
H.ack=function(result)
  H.mail[0x144]=result or 1
  H.mail[0x140]=H.mail[0x13c]
end
"""


def setup(options=SHOP):
    game = started(Game(RATCHETRA), options)
    game.lua.execute(MOCK)
    assert status(game)["shop_helper"] == "ready"
    return game


def purchase(game, number=1004):
    game.fire("WeaponAddedEvent", WeaponType=number)
    game.fire("VendorPurchaseEvent", WeaponName="ProtoShotgun")
    game.fire("VendorPurchaseEvent", WeaponName="ProtoShotgun")
    game.fire("PurchaseWeaponEvent", WeaponName="WEAPON_PROTOSHOTGUN", WeaponConfig=ENFORCER_CONFIG)


def ack(game, result=1):
    game.h.ack(result)
    game.frame(1)


def test_purchase_sends_one_check_and_releases_the_weapon_for_a_later_reward():
    g = setup()
    purchase(g)
    assert checks(g) == ["vendor:enforcer"]
    assert list(g.h.requested.values()) == ["9B8612453FB9E793"]
    assert status(g)["shop_pending"] == "1"
    ack(g)
    assert status(g)["shop_sent"] == "1"
    assert status(g)["received"] == "0"
    assert g.eval("RANDO.state.real['weapon:enforcer']") is None
    assert g.eval("RANDO.state.inventory['weapon:enforcer']") is None
    assert g.eval("RANDO.state.weapon_types[1004]") is None
    receive(g, "hoverboots")
    assert g.eval("RANDO.state.inventory['weapon:enforcer']") is None
    assert g.eval("RANDO.state.inventory.hoverboots") is True
    assert g.h.purchase_requests == 1


@pytest.mark.parametrize("reward", ["weapon:enforcer", "progressive:enforcer", "omega:enforcer"])
def test_same_item_reward_waits_for_the_return_then_queues_once(reward):
    g = setup({**PROGRESSIVE, "shop_checks": True} if reward.startswith("progressive") else SHOP)
    purchase(g)
    assert g.call("ap_receive", 1, [[reward, "Player"]]) == "wait"
    assert status(g)["received"] == "0"
    ack(g)
    # A delayed equip notification must not eat the actual reward.
    g.fire("UserEquippedWeaponEvent", WeaponName="ProtoShotgun")
    receive(g, reward)
    assert g.eval("RANDO.state.real['weapon:enforcer'].status") == "queued"
    assert g.call("ap_receive", 1, [[reward, "Player"]]) == "1"
    assert checks(g) == ["vendor:enforcer"]
    assert g.h.purchase_requests == 1


@pytest.mark.parametrize("reward", ["weapon:enforcer", "progressive:enforcer", "omega:enforcer"])
def test_legitimate_weapon_is_never_taken_back(reward):
    g = setup({**PROGRESSIVE, "shop_checks": True} if reward.startswith("progressive") else SHOP)
    receive(g, reward)
    purchase(g)
    assert g.h.purchase_requests == 0
    assert checks(g) == ["vendor:enforcer"]


def test_two_different_purchases_are_serialized():
    g = setup()
    purchase(g)
    g.fire("PurchaseWeaponEvent", WeaponName="WEAPON_PROTOGRENADE")
    assert status(g)["shop_pending"] == "2"
    ack(g)
    g.frame(1)
    assert list(g.h.requested.values()) == ["9B8612453FB9E793", "AC67940BC647D31D"]
    ack(g)
    assert status(g)["shop_pending"] == "0"
    assert len(checks(g)) == 2


def test_repeat_purchase_refunded_once_and_duplicate_notification_ignored():
    g = setup()
    purchase(g)
    ack(g)
    g.fire("PurchaseWeaponEvent", WeaponName="ProtoShotgun")
    assert g.h.purchase_requests == 1
    assert g.eval("#RANDO.state.currency_queue") == 0
    purchase(g, 1005)
    ack(g)
    assert g.h.purchase_requests == 2
    assert checks(g) == ["vendor:enforcer"]
    assert g.eval("#RANDO.state.currency_queue") == 1
    assert g.eval("RANDO.state.currency_queue[1].count") == 1250


def test_one_bolt_burst_pistol_is_neither_a_check_nor_a_free_weapon():
    g = setup()
    g.fire("WeaponAddedEvent", WeaponType=1005)
    g.fire("PurchaseWeaponEvent", WeaponName="BurstPistol")
    ack(g)
    assert not checks(g)
    assert g.h.purchase_requests == 1
    assert g.eval("RANDO.state.currency_queue[1].count") == 1
    assert g.eval("RANDO.state.real['weapon:burst_pistol']") is None


def test_helper_error_does_not_fake_success_or_retry():
    g = setup()
    purchase(g)
    ack(g, 2)
    g.frame(10)
    assert status(g)["shop_error"] == "helper result 2"
    assert status(g)["shop_sent"] == "0"
    assert g.h.purchase_requests == 1
    assert g.eval("RANDO.state.real['weapon:enforcer'].status") == "owned"
    assert checks(g) == ["vendor:enforcer"]


def test_no_removal_outside_shop_checks_or_for_an_unmapped_weapon():
    g = setup({**SHOP, "shop_checks": False})
    purchase(g)
    assert g.h.purchase_requests == 0
    g = setup()
    g.fire("PurchaseWeaponEvent", WeaponName="Unknown")
    assert g.h.purchase_requests == 0
    assert not checks(g)


def test_native_list_matches_all_shop_ids_and_burst_pistol():
    g = setup()
    vendor = list(g.eval("AP_BRIDGE.VENDOR_WEAPONS").values())
    assert len(set(vendor)) == 16
    for name in vendor + ["burst_pistol"]:
        entry = g.eval(f"RANDO_DATA.items['weapon:{name}']")
        g.fire("WeaponAddedEvent", WeaponType=1004 + g.h.purchase_requests)
        weapon = entry.config.split("/")[-1].removeprefix("wpn_").removesuffix("_item.config")
        g.fire("PurchaseWeaponEvent", WeaponName="WEAPON_" + weapon.upper())
        assert g.h.requested[g.h.purchase_requests] == entry.id
        ack(g)
    assert set(checks(g)) == {"vendor:" + w for w in vendor}
    assert status(g)["shop_sent"] == "17"
    header = (Path(__file__).resolve().parents[1] / "native" / "ap_shop.h").read_text(encoding="utf-8")
    shop, manual = header.split("static const u64 ap_repair_extra[]")
    assert set(g.h.requested.values()) == set(re.findall(r"0x([0-9A-F]{16})ull", shop))
    extra = ["box_breaker", "glitch", "hoverboots", "map_o_matic", "omniglove",
             "weapon:bouncer", "weapon:pixelizer", "weapon:ryno_8"]
    assert {g.eval(f"RANDO_DATA.items['{k}'].id") for k in extra} == set(re.findall(r"0x([0-9A-F]{16})ull", manual))


def test_timeout_retracts_unconsumed_request_and_unblocks_rewards():
    g = setup()
    purchase(g)
    g.frame(125)
    assert status(g)["shop_error"] == "helper timeout"
    assert status(g)["shop_pending"] == status(g)["shop_sent"] == "0"
    assert g.h.mail[0x13C] == 0
    assert g.h.purchase_requests == 1
    receive(g, "hoverboots")
    assert g.eval("RANDO.state.inventory.hoverboots") is True


def test_wrong_seed_cannot_change_the_shop_or_deliver():
    g = setup()
    assert g.call("ap_set_seed", "ap-999-2", SHOP) == "wrong_seed"
    purchase(g)
    assert g.call("ap_receive", 1, [["weapon:enforcer", "Player"]]) == "wait"
    assert g.h.purchase_requests == 0
    assert not checks(g)


def test_saved_shops_and_stale_added_events_cannot_trigger_removal():
    g = setup()
    g.lua.execute("RANDO.state.ap_shop = {['vendor:enforcer']=true}")
    g.frame(2)
    g.fire("WeaponAddedEvent", WeaponType=1004)
    g.frame(20)
    g.fire("PurchaseWeaponEvent", WeaponName="ProtoShotgun")
    assert g.h.purchase_requests == 0
    assert g.eval("#RANDO.state.currency_queue") == 0


LOCK_VENDOR = r"""
local H, g = HARNESS, RANDO_REAL
local orig_write, orig_read = rivet.write, rivet.read
local obj, array, strings = 0x43210000, 0x43211000, 0x43214000
local data, slots, pack = {}, {}, string.pack
local function put(p,b) for i=1,#b do data[p+i-1]=b:byte(i) end end
local function get(p,n)
  local res={}
  for i=0,n-1 do res[i+1]=string.char(data[p+i] or 0) end
  return table.concat(res)
end
local function addr(a) return tonumber(a,16) end
rivet.read=function(a,n)
  if addr(a)<obj then return orig_read(a,n) end
  return (get(addr(a),n):gsub(".",function(c) return string.format("%02X ",c:byte()) end))
end
rivet.write=function(a,hex)
  if addr(a)<obj then return orig_write(a,hex) end
  if H.fail_write==addr(a) then error("test refusal") end
  local i=0
  for b in hex:gmatch("%x%x") do data[addr(a)+i]=tonumber(b,16); i=i+1 end
end
rivet.hash=RANDO_TRAVEL.hash
g.lookup_config=function(id,done)
  assert(id=="AE5CE1E22662E244")
  done(string.format("%X",obj))
end
put(obj+72,pack("<I8I4I4",array,21,21))
for i=0,20 do
  local row=array+i*248
  put(row,pack("<I8",0x23456000))
  local w=i==0 and "burst_pistol" or AP_BRIDGE.VENDOR_WEAPONS[i]
  if w then
    slots[w]=row
    local entry=RANDO_DATA.items["weapon:"..w]
    put(row+20,pack("<I8",tonumber(entry.id,16)))
    put(row+32,pack("<I4",i==0 and 1 or entry.price))
    for j=0,3 do
      local s=j%2==0 and "MIS_INTRO" or "OBJ_INTRO_PROLOGUE"
      if i>6 then s=s.."_LONGER" end
      local p=strings+i*256+j*64
      put(p,s.."\0")
      put(row+40+16*j,pack("<I8I4I4",p,#s,rivet.hash(s)))
    end
  end
end
H.snapshot=function() return get(array,21*248)..get(strings,17*256) end
H.original=H.snapshot()
H.row=function(w) return slots[w] end
H.shared=function(w) local p=slots[w];put(p+72,get(p+40,8)) end
H.get=function(w,off) return (get(string.unpack("<I8",get(slots[w]+off,8)),40):match("^[^%z]*")) end
H.price=function(w) return (string.unpack("<I4",get(slots[w]+32,4))) end
"""


def vendor_setup():
    g = setup()
    g.lua.execute(LOCK_VENDOR)
    g.frame(6)
    return g


def test_padlock_only_changes_purchase_requirements_then_restores_on_delivery():
    g = vendor_setup()
    assert status(g)["shop_locked"] == "burst_pistol", status(g)
    purchase(g)
    ack(g)
    g.frame(6)
    assert status(g)["shop_locked"] == "burst_pistol,enforcer"
    assert g.h.get("enforcer", 40) == "MIS_INTRO"
    assert g.h.get("enforcer", 56) == "OBJ_INTRO_PROLOGUE"
    assert g.h.price("enforcer") == 1250
    assert g.h.get("enforcer", 72) == "MIS_APCHK"
    assert g.h.get("enforcer", 88) == "OBJ_AP_CHECKED_BUY"
    assert g.h.get("shatterbomb", 72) == "MIS_INTRO_LONGER"
    receive(g, "weapon:enforcer", "weapon:burst_pistol")
    # Run only the lock callback here. The ordinary grant mailbox is outside this fixture.
    for _ in range(2):
        g.lua.execute("AP_BRIDGE.refresh_shop_locks()")
    assert status(g)["shop_locked"] == ""
    assert g.eval("HARNESS.original == HARNESS.snapshot()")


def test_padlock_restores_every_byte_on_disabling_shop_checks():
    g = vendor_setup()
    g.lua.execute("RANDO.state.ap_shop = {['vendor:mr_fungi']=true}; RANDO.loads_seen = 55")
    g.frame(6)
    assert status(g)["shop_locked"] == "burst_pistol,mr_fungi"
    g.lua.execute("AP_BRIDGE.options.shop_checks=false")
    g.frame(12)
    assert not status(g)["shop_locked"]
    assert g.eval("HARNESS.original == HARNESS.snapshot()")


@pytest.mark.parametrize("fault", ["HARNESS.shared('burst_pistol')", "HARNESS.fail_write=HARNESS.row('burst_pistol')+100"])
def test_shared_strings_and_failed_writes_leave_vendor_intact(fault):
    g = setup()
    g.lua.execute(LOCK_VENDOR)
    g.lua.execute(fault + "; HARNESS.before = HARNESS.snapshot()")
    g.frame(6)
    assert status(g)["lock_error"]
    assert g.eval("HARNESS.before == HARNESS.snapshot()")


def test_restored_checks_relock_without_removing_existing_items():
    g = vendor_setup()
    g.lua.execute("""
      RANDO.state.ap_shop = {}
      for _, w in ipairs(AP_BRIDGE.VENDOR_WEAPONS) do RANDO.state.ap_shop['vendor:'..w]=true end
      RANDO.state.inventory['weapon:enforcer']=true
      RANDO.loads_seen = 80
    """)
    g.frame(100)
    rows = set(status(g)["shop_locked"].split(","))
    assert len(rows) == 16
    assert "enforcer" not in rows
    assert "shatterbomb" in rows
    assert g.h.purchase_requests == 0
    assert not status(g).get("lock_error")
    g.lua.execute("AP_BRIDGE.options.shop_checks=false")
    g.frame(100)
    assert g.eval("HARNESS.original == HARNESS.snapshot()")


def test_server_reconnect_relocks_only_valid_vendor_checks():
    g = vendor_setup()
    g.call("ap_shop_info", [], ["vendor:shatterbomb", "vendor:burst_pistol", "planet:corson_v", "unknown"])
    g.frame(190)
    assert checks(g) == ["vendor:shatterbomb"]
    assert status(g)["shop_locked"] == "burst_pistol,shatterbomb"
    assert g.h.purchase_requests == 0
    assert g.eval("#RANDO.state.currency_queue") == 0
