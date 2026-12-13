from dataclasses import dataclass

from Options import Choice, DeathLink, DefaultOnToggle, NamedRange, PerGameCommonOptions, Range, Toggle


class Goal(Choice):
    """What you need to do to finish.

    emperor_nefarious: finish the final battle on Corson V. Every other planet visit has to be done first.
    gold_bolts: find a number of Gold Bolts (see gold_bolts_required).
    """
    display_name = "Goal"
    option_emperor_nefarious = 0
    option_gold_bolts = 1
    default = 0


class GoldBoltsRequired(Range):
    """How many Gold Bolts the gold_bolts goal needs. The game has 25."""
    display_name = "Gold Bolts Required"
    range_start = 1
    range_end = 25
    default = 20


class OmegaWeapons(DefaultOnToggle):
    """Put the 20 Omega weapon upgrades in the item pool. An Omega upgrade received before its weapon brings the
    weapon with it."""
    display_name = "Omega Weapons"


class ArsenalRestoredWeapons(Toggle):
    """Add the 9 weapons of the ARSENAL_RESTORED mod to the item pool. Only turn this on if that mod is installed."""
    display_name = "ARSENAL_RESTORED Weapons"


class ArmorPods(DefaultOnToggle):
    """Armor pods (pocket dimensions, Zurkie's challenges, the Lorb monk) send checks, and the armor pieces they
    normally give become items. Their locations never hold an item anyone needs to progress."""
    display_name = "Armor Pods"


class Collectibles(DefaultOnToggle):
    """The 10 Spybots and 12 Lorbs send checks. RatchetRA has not confirmed their pickup events in the game yet, so
    these locations only ever hold filler."""
    display_name = "Spybots and Lorbs"


class ShopChecks(Toggle):
    """Buying each of Ms. Zurkon's 16 weapons the first time sends a check. She sells her own weapons, as in the
    normal game, and the weapon you buy is yours; it stays in the item pool too, so whichever comes first gives it
    (with progressive_weapons, buying gives the weapon, and its Progressive items still raise its level cap).
    How dear a weapon may be and still hold an item someone needs is up to shop_progression_max_price. Each time her
    shop opens, the client lists what buying each weapon still for sale sends (and /shop does any time)."""
    display_name = "Shop Checks"


class ShopProgressionMaxPrice(NamedRange):
    """With shop_checks: Ms. Zurkon's weapons that cost at most this many Bolts may hold an item someone needs to
    finish; dearer ones only hold items nobody needs. Bolts are not part of the logic, so a high limit can ask you to
    gather Bolts before you can go on. Her prices run from 1,250 (Enforcer, Shatterbomb) to 40,000 (Headhunter).
    0: none of them; 40000: all of them."""
    display_name = "Shop Progression Max Price"
    range_start = 0
    range_end = 40000
    default = 10000
    special_range_names = {"none": 0, "cheap": 10000, "all": 40000}


class RaritaniumChecks(NamedRange):
    """Collecting Raritanium sends checks: one for every 25 you collect, up to this total (0: none). You keep every
    crystal. Only Raritanium you pick up in the game counts, not Raritanium items from Archipelago, and spending it
    takes nothing back. These hold items nobody needs to finish, because how much Raritanium a whole playthrough gives
    has not been measured yet: 250 (10 checks) or 500 (20 checks) is a safe start."""
    display_name = "Raritanium Checks"
    range_start = 0
    range_end = 1000
    default = 0
    special_range_names = {"off": 0, "some": 250, "many": 500, "all": 1000}


class StartingWeapons(Range):
    """Random weapons you start with, besides the Burst Pistol the prologue gives you."""
    display_name = "Starting Weapons"
    range_start = 0
    range_end = 4
    default = 2


class ExtraStartingCoordinates(Range):
    """Extra planet Coordinates you start with. You always start with Corson V, Nefarious City and Scarstu Debris
    Field (Zurkie's Battleplex)."""
    display_name = "Extra Starting Coordinates"
    range_start = 0
    range_end = 7
    default = 0


class BoltsPercent(Range):
    """Of the filler items, the share that is Bolts. The rest is Raritanium."""
    display_name = "Bolts Percent"
    range_start = 0
    range_end = 100
    default = 60


class WeaponXPPercent(Range):
    """Of the filler items, the share that is weapon XP (2000 to 10000 at a time), before Bolts and Raritanium are
    shared out. RatchetRA gives it to an Omega weapon you hold first, otherwise to the weapon you hold with the least
    XP. Ignored with progressive_weapons, whose level caps would only hold it back."""
    display_name = "Weapon XP Percent"
    range_start = 0
    range_end = 100
    default = 0


class ProgressiveWeapons(Choice):
    """Each weapon becomes a stack of Progressive items, as in the Ratchet & Clank 3 world.
    off: a weapon is one item, and it levels up as in the normal game.
    manual_leveling: the first Progressive item of a weapon gives you the weapon, and each one after it lets it reach
    one more level (2, 3, 4, 5). The last one also gives its Omega upgrade when omega_weapons is on. A weapon at its
    cap stops gaining XP; the XP it earns there is kept and handed back when its next Progressive item arrives.
    The cap in the game has not been tried in the game yet."""
    display_name = "Progressive Weapons"
    option_off = 0
    option_manual_leveling = 1
    default = 0


class WeaponLevelChecks(Choice):
    """Weapon level-ups send checks, from level 2 up to the level chosen, for every weapon in your slot. They only
    ever hold items nobody needs to finish, so you are never made to grind. weapon_xp_multiplier makes them quicker."""
    display_name = "Weapon Level Checks"
    option_off = 1
    option_up_to_level_2 = 2
    option_up_to_level_3 = 3
    option_up_to_level_4 = 4
    option_up_to_level_5 = 5
    default = 1


class HeroLevelChecks(Range):
    """How many of your hero level-ups send checks (levels 2 to this + 1). The game's level cap is not confirmed yet,
    so these only ever hold filler. hero_xp_multiplier makes them quicker."""
    display_name = "Hero Level Checks"
    range_start = 0
    range_end = 19
    default = 0


class EconomyMultiplier(Range):
    range_start = 1
    range_end = 10
    default = 1


class BoltMultiplier(EconomyMultiplier):
    """Multiplies the Bolts you pick up in the game, using the game's own Bolt multiplier setting. 1 is normal."""
    display_name = "Bolt Multiplier"


class RaritaniumMultiplier(EconomyMultiplier):
    """Multiplies the Raritanium you pick up in the game, using the game's own setting. 1 is normal."""
    display_name = "Raritanium Multiplier"


class WeaponXPMultiplier(EconomyMultiplier):
    """Multiplies the XP your weapons earn, using the game's own setting. 1 is normal."""
    display_name = "Weapon XP Multiplier"


class HeroXPMultiplier(EconomyMultiplier):
    """Multiplies the XP your hero earns (hero levels raise your maximum health), using the game's own setting.
    1 is normal."""
    display_name = "Hero XP Multiplier"


@dataclass
class RiftApartOptions(PerGameCommonOptions):
    goal: Goal
    gold_bolts_required: GoldBoltsRequired
    omega_weapons: OmegaWeapons
    arsenal_restored_weapons: ArsenalRestoredWeapons
    armor_pods: ArmorPods
    collectibles: Collectibles
    shop_checks: ShopChecks
    shop_progression_max_price: ShopProgressionMaxPrice
    starting_weapons: StartingWeapons
    extra_starting_coordinates: ExtraStartingCoordinates
    bolts_percent: BoltsPercent
    weapon_xp_percent: WeaponXPPercent
    progressive_weapons: ProgressiveWeapons
    weapon_level_checks: WeaponLevelChecks
    hero_level_checks: HeroLevelChecks
    raritanium_checks: RaritaniumChecks
    bolt_multiplier: BoltMultiplier
    raritanium_multiplier: RaritaniumMultiplier
    weapon_xp_multiplier: WeaponXPMultiplier
    hero_xp_multiplier: HeroXPMultiplier
    death_link: DeathLink
