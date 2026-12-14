-- RatchetRA v0.75 and the AP bridge have several consumers for each of
-- these events. Share the native slot during script loading (09 through
-- 20) and leave rivet_hook's other events and its runtime API alone.
local shared = {
  GadgetItemAddedEvent = {}, WeaponAddedEvent = {},
  PurchaseWeaponEvent = {}, VendorPurchaseEvent = {},
}
local native, saved = rivet.on_event, 0
local function subscribe(class, fn)
  local handlers = shared[class]
  if not handlers or type(fn) ~= "function" then return native(class, fn) end
  if #handlers == 0 then
    -- Register first. On failure the caller can retry without keeping a
    -- handler for an event that never successfully registered.
    native(class, function(ev)
      for i = 1, #handlers do
        local ok, err = pcall(handlers[i], ev)
        if not ok then rivet.log("[ap] event handler failed", class, i, tostring(err)) end
      end
    end)
  else
    saved = saved + 1
  end
  handlers[#handlers+1] = fn
end

rivet.on_event = subscribe
function AP_finish_event_setup()
  if rivet.on_event == subscribe then rivet.on_event = native end
  AP_finish_event_setup = nil
  return saved
end
