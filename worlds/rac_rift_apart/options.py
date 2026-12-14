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
    """Armor pods send checks and their pieces become items, including all three Robot Disguise pieces.
    Armor checks never hold required progression. Physical pickup prevention is experimental on Epic."""
    display_name = "Armor Pods"


class Collectibles(DefaultOnToggle):
    """The 10 Spybots and 12 Lorbs send checks. These locations hold only filler
    while pickup detection is being tested."""
    display_name = "Spybots and Lorbs"


class ShuffleHoverboots(DefaultOnToggle):
    """Put Hoverboots in the item pool. Logic requires them for Torren IV and Ardolis.
    Turn off to receive them from Archipelago at the start."""
    display_name = "Shuffle Hoverboots"


class ShuffleMapOMatic(Toggle):
    """Put Map-O-Matic in the item pool. Leave off to receive it from Archipelago at the start."""
    display_name = "Shuffle Map-O-Matic"


class RequireOmniglove(Toggle):
    """Experimental. Require the AP Omniglove upgrade for Phantom Dash, wall panels and finishing
    Nefarious City. The bridge requests removal of the free story copy. Swingshot and Rift Tether
    remain available. Requires the matching bridge and APR1 helper."""
    display_name = "Require AP Omniglove"


class StoryObjectiveChecks(Toggle):
    """Check the first Gastropub meeting on Scarstu in addition to the story mission. Experimental, filler only."""
    display_name = "Story Objective Checks"


class ArenaChecks(Toggle):
    """Each different Battleplex challenge you win sends one check, up to 15. Replays do not count.
    The three cup locations wait for their own cup completions. Experimental, filler only."""
    display_name = "Arena Checks"


class ShopChecks(Toggle):
    """Each of Ms. Zurkon's 16 weapon purchases sends a check. With the AP shop helper installed, buying a check
    spends bolts and the helper takes back the shop copy. Archipelago decides which item goes to which player.
    If you receive the weapon first, its check is sent automatically because the game marks it owned.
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
    """Number of random weapons to start with. The Burst Pistol is eligible like every other weapon."""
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
    """Share of non-XP filler that gives Bolts. The rest gives 5, 10 or 15 Raritanium."""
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
    cap is locked at the start of its level: it gains no XP until its next Progressive item, and the XP it earns
    meanwhile is lost."""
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
    shuffle_hoverboots: ShuffleHoverboots
    shuffle_map_o_matic: ShuffleMapOMatic
    require_omniglove: RequireOmniglove
    story_objective_checks: StoryObjectiveChecks
    arena_checks: ArenaChecks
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
