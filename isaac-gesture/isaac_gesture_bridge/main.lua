local mod = RegisterMod("Isaac Gesture Bridge", 1)
local game = Game()
local commands = {"gridspawn 1500", "spawn 4.3.0", "spawn 5.10.3", "spawn 5.10.1", "spawn 5.10.4"}
local floor, used, running = "", "", false
local function levelKey()
    local level = game:GetLevel()
    return table.concat({game:GetSeeds():GetStartSeed(),level:GetStage(),level:GetStageType(),
        level:GetDungeonPlacementSeed()},":") .. "|"
end
local function save()
    mod:SaveData(floor .. used)
end
mod:AddCallback(ModCallbacks.MC_POST_GAME_STARTED,function(_,continued)
    floor, used, running = levelKey(), "", true
    if continued and mod:HasData() then
        local data = mod:LoadData()
        if data:sub(1,#floor)==floor then used=data:sub(#floor+1) end
    end
    save()
end)
mod:AddCallback(ModCallbacks.MC_PRE_GAME_EXIT,function()
    running=false
end)
local function marker()
    return Input.IsButtonPressed(Keyboard.KEY_KP_0,0)
end
local previous={}
local function halfHeart(p)
    return p:GetHearts()+p:GetSoulHearts()==1 and p:GetBoneHearts()==0 and p:GetEternalHearts()==0
end
local function pressed(key)
    local down=Input.IsButtonPressed(key,0)
    local edge=down and not previous[key]
    previous[key]=down
    return edge
end
mod:AddCallback(ModCallbacks.MC_POST_UPDATE,function()
    if not running or game:IsPaused() then return end
    local current=levelKey()
    if current~=floor then floor,used=current,""; save() end
    if not marker() then previous={}; return end
    local player=Isaac.GetPlayer(0)
    if pressed(Keyboard.KEY_KP_7) then player:AnimateHappy() end
    if pressed(Keyboard.KEY_KP_8) then player:AnimateSad() end
    if pressed(Keyboard.KEY_KP_ADD) and not used:find("A",1,true) then
        player:UseCard(Card.CARD_SOUL_AZAZEL, UseFlag.USE_NOANIM)
        used=used.."A"
        save()
    end
    if pressed(Keyboard.KEY_KP_9) and not used:find("9",1,true) then
        player:UseActiveItem(CollectibleType.COLLECTIBLE_DATAMINER,UseFlag.USE_NOANIM,-1)
        used=used.."9"
        save()
    end
    if pressed(Keyboard.KEY_KP_DECIMAL) and halfHeart(player) then
        player:UseActiveItem(CollectibleType.COLLECTIBLE_BOOK_OF_BELIAL,UseFlag.USE_NOANIM,-1)
    end
    for i,command in ipairs(commands) do
        local digit=tostring(i)
        local edge=pressed(Keyboard.KEY_KP_0+i)
        if edge and not used:find(digit,1,true) then
            Isaac.ExecuteCommand(command)
            used=used..digit
            save()
            Isaac.DebugString("Gesture Bridge: "..command)
        end
    end
end)
-- Route the palm through the normal active-item action, preserving charge rules.
mod:AddCallback(ModCallbacks.MC_INPUT_ACTION,function(_,entity,hook,action)
    if action~=ButtonAction.ACTION_ITEM or not entity or not running or not marker() then return end
    local player=entity:ToPlayer()
    if not player or player.InitSeed~=Isaac.GetPlayer(0).InitSeed then return end
    if player:GetActiveItem(ActiveSlot.SLOT_PRIMARY)~=CollectibleType.COLLECTIBLE_TELEKINESIS then return end
    local palm=Input.IsButtonPressed(Keyboard.KEY_KP_6,0)
    if hook==InputHook.GET_ACTION_VALUE then return palm and 1.0 or 0.0 end
    if hook==InputHook.IS_ACTION_TRIGGERED then return Input.IsButtonTriggered(Keyboard.KEY_KP_6,0) end
    return palm
end)

mod:AddCallback(ModCallbacks.MC_PRE_MOD_UNLOAD,function(_,other)
    if other==mod then Isaac.DebugString("ISAAC_GESTURE_BRIDGE_OFF") end
end)
Isaac.DebugString("ISAAC_GESTURE_BRIDGE_ON")
