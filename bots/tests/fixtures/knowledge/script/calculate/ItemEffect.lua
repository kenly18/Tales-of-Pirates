function NewbieChest(role, Item)
    if GetCtrlBoat(role) ~= nil then
        SystemNotice(role, "Cannot open while using boat.")
        UseItemFailed(role)
        return
    end
    if GetItemID(Item) == 436 then
        if Lv(role) < 5 or GetChaFreeBagGridNum(role) < 4 then
            SystemNotice(role, "You need to be at least Level 5 and have at least 4 free inventory slots.")
            UseItemFailed(role)
            return
        end
        GiveItem(role, 0, 437, 1, 4)
        GiveItem(role, 0, 9, 1, 4)   
        GiveItem(role, 0, 4308, 1, 4)
        GiveItem(role, 0, 444, 1, 4) 
        GiveItem(role, 0, 6050, 1, 4)
        AddMoney(role, 0, 2500)
    end
    if GetItemID(Item) == 437 then
        if Lv(role) < 10 or GetChaAttr(role, ATTR_JOB) == 0 or GetChaFreeBagGridNum(role) < 9 then
            SystemNotice(role, "You need to be at least Level 10, have done First Class Advancement and have at least 9 free inventory slots.")
            UseItemFailed(role)
            return
        end
        if GetChaAttr(role, ATTR_JOB) == 1 or GetChaAttr(role, ATTR_JOB) == 8 or GetChaAttr(role, ATTR_JOB) == 9 then
            GiveItem(role, 0, 10, 1, 4)
            GiveItem(role, 0, 296, 1, 4)
        elseif GetChaAttr(role, ATTR_JOB) == 2 or GetChaAttr(role, ATTR_JOB) == 12 then
            GiveItem(role, 0, 32, 1, 4)
            GiveItem(role, 0, 311, 1, 4)
        elseif GetChaAttr(role, ATTR_JOB) == 4 or GetChaAttr(role, ATTR_JOB) == 16 then
            GiveItem(role, 0, 80, 1, 4)
            if GetChaTypeID(role) == 1 or GetChaTypeID(role) == 3 then
                GiveItem(role, 0, 336, 1, 4)
            elseif GetChaTypeID(role) == 4 then
                GiveItem(role, 0, 351, 1, 4)
                GiveItem(role, 0, 2202, 1, 4)
            end
        elseif
            GetChaAttr(role, ATTR_JOB) == 5 or GetChaAttr(role, ATTR_JOB) == 13 or GetChaAttr(role, ATTR_JOB) == 14 then
            GiveItem(role, 0, 104, 1, 4)
            if GetChaTypeID(role) == 3 then
                GiveItem(role, 0, 372, 1, 4)
            elseif GetChaTypeID(role) == 4 then
                GiveItem(role, 0, 359, 1, 4)
                GiveItem(role, 0, 2205, 1, 4)
            end
        end
        GiveItem(role, 0, 438, 1, 4)
        GiveItem(role, 0, 4602, 10, 4)
        GiveItem(role, 0, 4603, 10, 4)
        GiveItem(role, 0, 4604, 10, 4)
		GiveItem(role, 0, 445, 1, 4)
        AddMoney(role, 0, 5000)
    end
    if GetItemID(Item) == 438 then
        if Lv(role) < 15 or GetChaAttr(role, ATTR_JOB) == 0 or GetChaFreeBagGridNum(role) < 6 then
            SystemNotice(role, "You need to be at least Level 15, have done First Class Advancement and have at least 6 free inventory slots.")
            UseItemFailed(role)
            return
        end
        if GetChaAttr(role, ATTR_JOB) == 1 or GetChaAttr(role, ATTR_JOB) == 8 or GetChaAttr(role, ATTR_JOB) == 9 then
            GiveItem(role, 0, 2, 1, 4)
            GiveItem(role, 0, 291, 1, 4)
        elseif GetChaAttr(role, ATTR_JOB) == 2 or GetChaAttr(role, ATTR_JOB) == 12 then
            GiveItem(role, 0, 26, 1, 4)
            GiveItem(role, 0, 306, 1, 4)
        elseif GetChaAttr(role, ATTR_JOB) == 4 or GetChaAttr(role, ATTR_JOB) == 16 then
            GiveItem(role, 0, 74, 1, 4)
            if GetChaTypeID(role) == 1 or GetChaTypeID(role) == 3 then
                GiveItem(role, 0, 338, 1, 4)
            elseif GetChaTypeID(role) == 4 then
                GiveItem(role, 0, 386, 1, 4)
            end
        elseif
            GetChaAttr(role, ATTR_JOB) == 5 or GetChaAttr(role, ATTR_JOB) == 13 or
                GetChaAttr(role, ATTR_JOB) == 14
         then
            GiveItem(role, 0, 98, 1, 4)
            if GetChaTypeID(role) == 3 then
                GiveItem(role, 0, 366, 1, 4)
            elseif GetChaTypeID(role) == 4 then
                GiveItem(role, 0, 381, 1, 4)
            end
        end

        GiveItem(role, 0, 439, 1, 4)
		GiveItem(role, 0, 4264, 1, 4)
		GiveItem(role, 0, 3351, 1, 4)
		GiveItem(role, 0, 3352, 1, 4)
		GiveItem(role, 0, 3353, 1, 4)
		GiveItem(role, 0, 446, 1, 4)
        AddMoney(role, 0, 7500)
    end
    if GetItemID(Item) == 439 then
        if Lv(role) < 20 or GetChaAttr(role, ATTR_JOB) == 0 or GetChaFreeBagGridNum(role) < 6 then
            SystemNotice(role, "You need to be at least Level 20, have done First Class Advancement and have at least 6 free inventory slots.")
            UseItemFailed(role)
            return
        end
        if GetChaAttr(role, ATTR_JOB) == 1 or GetChaAttr(role, ATTR_JOB) == 8 or GetChaAttr(role, ATTR_JOB) == 9 then
            GiveItem(role, 0, 14, 1, 4)
            GiveItem(role, 0, 297, 1, 4)
        elseif GetChaAttr(role, ATTR_JOB) == 2 or GetChaAttr(role, ATTR_JOB) == 12 then
            GiveItem(role, 0, 33, 1, 4)
            GiveItem(role, 0, 313, 1, 4)
        elseif GetChaAttr(role, ATTR_JOB) == 4 or GetChaAttr(role, ATTR_JOB) == 16 then
            GiveItem(role, 0, 81, 1, 4)
            if GetChaTypeID(role) == 1 or GetChaTypeID(role) == 3 then
                GiveItem(role, 0, 337, 1, 4)
            elseif GetChaTypeID(role) == 4 then
                GiveItem(role, 0, 352, 1, 4)
            end
        elseif GetChaAttr(role, ATTR_JOB) == 5 or GetChaAttr(role, ATTR_JOB) == 13 or GetChaAttr(role, ATTR_JOB) == 14 then
            GiveItem(role, 0, 105, 1, 4)
            if GetChaTypeID(role) == 3 then
                GiveItem(role, 0, 373, 1, 4)
            elseif GetChaTypeID(role) == 4 then
                GiveItem(role, 0, 360, 1, 4)
            end
        end
        GiveItem(role, 0, 447, 1, 4)
        GiveItem(role, 0, 440, 1, 4)
        GiveItem(role, 0, 3844, 1, 4)
        AddMoney(role, 0, 10000)
    end
    if GetItemID(Item) == 440 then
        if Lv(role) < 25 or GetChaAttr(role, ATTR_JOB) == 0 or GetChaFreeBagGridNum(role) < 5 then
            SystemNotice(role, "You need to be at least Level 25, have done First Class Advancement and have at least 5 free inventory slots.")
            UseItemFailed(role)
            return
        end
        if GetChaAttr(role, ATTR_JOB) == 1 or GetChaAttr(role, ATTR_JOB) == 8 or GetChaAttr(role, ATTR_JOB) == 9 then
            GiveItem(role, 0, 3, 1, 11)
            GiveItem(role, 0, 293, 1, 4)
        elseif GetChaAttr(role, ATTR_JOB) == 2 or GetChaAttr(role, ATTR_JOB) == 12 then
            GiveItem(role, 0, 27, 1, 11)
            GiveItem(role, 0, 307, 1, 4)
        elseif GetChaAttr(role, ATTR_JOB) == 4 or GetChaAttr(role, ATTR_JOB) == 16 then
            GiveItem(role, 0, 75, 1, 11)
            if GetChaTypeID(role) == 1 or GetChaTypeID(role) == 3 then
                GiveItem(role, 0, 340, 1, 4)
            elseif GetChaTypeID(role) == 4 then
                GiveItem(role, 0, 350, 1, 4)
            end
        elseif
            GetChaAttr(role, ATTR_JOB) == 5 or GetChaAttr(role, ATTR_JOB) == 13 or
                GetChaAttr(role, ATTR_JOB) == 14
         then
            GiveItem(role, 0, 99, 1, 11)
            if GetChaTypeID(role) == 3 then
                GiveItem(role, 0, 368, 1, 4)
            elseif GetChaTypeID(role) == 4 then
                GiveItem(role, 0, 389, 1, 4)
            end
        end
        GiveItem(role, 0, 441, 1, 4)
        GiveItem(role, 0, 448, 1, 4)
        GiveItem(role, 0, 262, 1, 4)
        AddMoney(role, 0, 12500)
    end
    if GetItemID(Item) == 441 then
        if Lv(role) < 30 or GetChaAttr(role, ATTR_JOB) == 0 or GetChaFreeBagGridNum(role) < 5 then
            SystemNotice(role, "You need to be at least Level 30, have done First Class Advancement and have at least 5 free inventory slots.")
            UseItemFailed(role)
            return
        end
        if GetChaAttr(role, ATTR_JOB) == 1 or GetChaAttr(role, ATTR_JOB) == 8 or GetChaAttr(role, ATTR_JOB) == 9 then
            GiveItem(role, 0, 12, 1, 4)
            GiveItem(role, 0, 298, 1, 4)
        elseif GetChaAttr(role, ATTR_JOB) == 2 or GetChaAttr(role, ATTR_JOB) == 12 then
            GiveItem(role, 0, 34, 1, 4)
            GiveItem(role, 0, 314, 1, 4)
        elseif GetChaAttr(role, ATTR_JOB) == 4 or GetChaAttr(role, ATTR_JOB) == 16 then
            GiveItem(role, 0, 82, 1, 4)
            if GetChaTypeID(role) == 1 or GetChaTypeID(role) == 3 then
                GiveItem(role, 0, 339, 1, 4)
            elseif GetChaTypeID(role) == 4 then
                GiveItem(role, 0, 354, 1, 4)
            end
        elseif
            GetChaAttr(role, ATTR_JOB) == 5 or GetChaAttr(role, ATTR_JOB) == 13 or
                GetChaAttr(role, ATTR_JOB) == 14
         then
            GiveItem(role, 0, 106, 1, 4)
            if GetChaTypeID(role) == 3 then
                GiveItem(role, 0, 374, 1, 4)
            elseif GetChaTypeID(role) == 4 then
                GiveItem(role, 0, 361, 1, 4)
            end
        end
        GiveItem(role, 0, 442, 1, 4)
        GiveItem(role, 0, 449, 1, 4)
        AddMoney(role, 0, 15000)
    end
    if GetItemID(Item) == 442 then
        if Lv(role) < 35 or GetChaAttr(role, ATTR_JOB) == 0 or GetChaFreeBagGridNum(role) < 3 then
            SystemNotice(role, "You need to be at least Level 35, have done First Class Advancement and have at least 3 free inventory slots.")
            UseItemFailed(role)
            return
        end
        GiveItem(role, 0, 443, 1, 4)
        GiveItem(role, 0, 451, 1, 4)
        AddMoney(role, 0, 17500)
    end
    if GetItemID(Item) == 443 then
        if Lv(role) < 40 or GetChaFreeBagGridNum(role) < 4 or
                (GetChaAttr(role, ATTR_JOB) >= 0 and GetChaAttr(role, ATTR_JOB) <= 5)
         then
            SystemNotice(role, "You need to be at least Level 40 to open this chest, have promoted to Second Class Advancement and have 4 free inventory slots available.")
            UseItemFailed(role)
            return
        end
		if GetChaAttr(role, ATTR_JOB) == 8 then
			GiveItem(role, 0, 300, 1, 95)
			GiveItem(role, 0, 15, 1, 95) 
			GiveItem(role, 0, 301, 1, 95)
			local R1,R2 = MakeItem(role, 20, 1, 11)
			local R3 = GetChaItem(role, 2, R2)
		elseif GetChaAttr(role, ATTR_JOB) == 9 then
			GiveItem(role, 0, 295, 1, 95)
			GiveItem(role, 0, 4, 1, 95) 
			GiveItem(role, 0, 302, 1, 95)
			local R1,R2 = MakeItem(role, 22, 1, 11)
			local R3 = GetChaItem(role, 2, R2)
		elseif GetChaAttr(role, ATTR_JOB) == 12 then 
			GiveItem(role, 0, 39, 1, 95) 
			GiveItem(role, 0, 310, 1, 95)
			GiveItem(role, 0, 315, 1, 95)
			local R1,R2 = MakeItem(role, 44, 1, 11)
			local R3 = GetChaItem(role, 2, R2)
		elseif GetChaAttr(role, ATTR_JOB)  == 13 then
			GiveItem(role, 0, 100, 1, 95)
			if GetChaTypeID(role) == 3 then 
				GiveItem(role, 0, 370, 1, 95)
				GiveItem(role, 0, 378, 1, 95)
			else 
				GiveItem(role, 0, 392, 1, 95) 
				GiveItem(role, 0, 388, 1, 95) 
			end
			local R1,R2 = MakeItem(role, 1440, 1, 11)
			local R3 = GetChaItem(role, 2, R2)
		elseif GetChaAttr(role, ATTR_JOB)  == 14 then
			GiveItem(role, 0, 101, 1, 95) 
			if GetChaTypeID(role) == 3 then 
				GiveItem(role, 0, 367, 1, 95) 
				GiveItem(role, 0, 375, 1, 95) 
			else  
				GiveItem(role, 0, 390, 1, 95) 
				GiveItem(role, 0, 362, 1, 95)
			end
			local R1,R2 = MakeItem(role, 107, 1, 11)
			local R3 = GetChaItem(role, 2, R2)
		elseif GetChaAttr(role, ATTR_JOB)  == 16 then
			GiveItem(role, 0, 76, 1, 95) 
			if GetChaTypeID(role) == 1 or GetChaTypeID(role) == 3 then 
				GiveItem( role, 0, 341, 1, 95)
				GiveItem( role, 0, 342, 1, 95)
			else 
				GiveItem( role, 0, 353, 1, 95)
				GiveItem( role, 0, 356, 1, 95)
			end
			local R1,R2 = MakeItem(role, 83 , 1 , 11)
			local R3 = GetChaItem(role, 2, R2)
        end
		GiveItem(role, 0, 450, 1, 4)
        GiveItem(role, 0, 855, 49, 4)
        AddMoney(role, 0, 200000)
    end
end
function AddPlayerSkill(role, Item)
	if KitbagLock(role, 0) == LUA_FALSE then
		PopupNotice(role, "Inventory is locked.")
		return
	end
    if IsChaStall(role) == LUA_TRUE then
        SystemNotice(role, "Cannot use while your stall is opened!")
        UseItemFailed(role)
        return
    end
	if GetCtrlBoat(role) ~= nil then 
		SystemNotice(role, "Cannot use while sailing!") 
		UseItemFailed(role) 
		return 
	end
    local ItemID = GetItemID(Item)
	if Server.Player.Skill[ItemID] ~= nil then
		local Skill = Server.Player.Skill[ItemID].Skill
		if Skill == nil then
			SystemNotice(role, "Please contact administrator since "..GetItemName(GetItemID(Item)).." currently has no use.")
			UseItemFailed(role)
			return
		end
		local SkillLevel = GetSkillLv(role, Skill)
		if SkillLevel ~= 0 then
			SystemNotice(role, "You already learn the skill. You are not able to use the book again.")
			UseItemFailed(role)
			return
		end
		local MinimumLv = Server.Player.Skill[ItemID].MinLevel
		local MaximumLv = Server.Player.Skill[ItemID].MaxLevel
		if MinimumLv ~= nil or MaximumLv ~= nil then
			if Lv(role) < MinimumLv or Lv(role) > MaximumLv then
				SystemNotice(role, "You didn't meet the level requirement to learn this skill.")
				UseItemFailed(role)
				return		
			end
		end
		local AddSkill = AddChaSkill(role, Skill, 1, 1, 1)
		if AddSkill == 0 then
			SystemNotice(role, "Something went wrong! Please report to administrator.")
			UseItemFailed(role)
			return
		end
	end
end
