/** Decision-local warning for a two-soldier squad. The two attacks are
 * possible replies, never requests for an enemy action or guaranteed hits.
 */
class APX_PairedControl extends Object
    dependson(X2GameRuleset, XComWorldData);

var private array<XComGameState_Unit> Soldiers, Casters;
var private int HelperSpin, HelperBind;

/** Require a live, owned ability which can clear its cooldown by next turn. */
private static function bool HasSpin(XComGameState_Unit Enemy)
{
    local StateObjectReference Ref;
    local XComGameState_Ability Spin;

    Ref = Enemy.FindAbility('Mindspin');
    if (Ref.ObjectID <= 0)
        return false;
    Spin = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
    return Spin != none && !Spin.bRemoved && Spin.OwnerStateObject.ObjectID == Enemy.ObjectID
        && Spin.GetMyTemplateName() == 'Mindspin' && Spin.GetCooldownRemaining() <= 1;
}

/** Capture possible rescuers regardless of AP already spent in the current turn. */
static function APX_PairedControl Capture(XComGameState_Unit Observer, const out array<StateObjectReference> Known)
{
    local APX_PairedControl View;
    local XComGameState_Unit Unit;
    local StateObjectReference Ref;

    View = new class'APX_PairedControl';
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Unit)
    {
        if (!Unit.bRemoved && class'APX_SquadPlanner'.static.IsLocalSoldier(Unit, Observer.GetAssociatedPlayerID())
            && !Unit.IsMindControlled() && Unit.IsAbleToAct())
            View.Soldiers.AddItem(Unit);
        if (View.Soldiers.Length > 2)
            return none;
    }
    if (View.Soldiers.Length != 2)
        return none;
    foreach Known(Ref)
    {
        Unit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Unit != none && !Unit.bRemoved && !Unit.bRemovedFromPlay && Observer.IsEnemyUnit(Unit)
            && Unit.IsAbleToAct() && HasSpin(Unit) && View.Casters.Find(Unit) == INDEX_NONE)
            View.Casters.AddItem(Unit);
    }
    if (View.Casters.Length == 0)
        return none;
    return View;
}

/** Sight is geometric. A blocked line does not predict where a caster will move. */
private function int SpinSource(XComGameState_Unit Soldier, TTile Tile, int ExcludeID)
{
    local XComGameState_Unit Caster;
    local GameRulesCache_VisibilityInfo Visibility;
    local TTile FromTile;
    local float Radius;

    if (Soldier.IsRobotic() || Soldier.IsImmuneToDamage('Mental')
        || Soldier.IsUnitAffectedByEffectName(class'X2Ability_CarryUnit'.default.CarryUnitEffectName))
        return 0;
    foreach Casters(Caster)
    {
        if (Caster.ObjectID == ExcludeID)
            continue;
        FromTile = Caster.TileLocation;
        Radius = Caster.GetCurrentStat(eStat_SightRadius) * class'XComWorldData'.const.WORLD_METERS_TO_UNITS_MULTIPLIER;
        if (Radius > 0.0 && VSize(`XWORLD.GetPositionFromTileCoordinates(FromTile)
            - `XWORLD.GetPositionFromTileCoordinates(Tile)) <= Radius
            && `XWORLD.CanSeeTileToTile(FromTile, Tile, Visibility))
            return Caster.ObjectID;
    }
    return 0;
}

/** Reset the fixed partner's lanes whenever the candidate mover changes. */
function XComGameState_Unit Begin(XComGameState_Unit Mover)
{
    local XComGameState_Unit Partner;

    HelperBind = 0;
    HelperSpin = 0;
    if (Soldiers.Find(Mover) == INDEX_NONE)
        return none;
    foreach Soldiers(Partner)
    {
        if (Partner != Mover)
        {
            HelperSpin = SpinSource(Partner, Partner.TileLocation, 0);
            return Partner;
        }
    }
    return none;
}

/** Store a distinct observed current pull-and-bind lane for the fixed partner. */
function RememberBind(int EnemyID)
{
    HelperBind = EnemyID;
}

/** One bounded premium for losing the only available rescuer in either order. */
function float Cost(XComGameState_Unit Soldier, TTile Tile, int BindSource)
{
    if ((BindSource > 0 && HelperSpin > 0 && HelperSpin != BindSource)
        || (HelperBind > 0 && SpinSource(Soldier, Tile, HelperBind) > 0))
        return 18.0;
    return 0.0;
}
