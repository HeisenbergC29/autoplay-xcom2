/** One decision's nominal thrown-grenade geometry from squad-visible former allies. */
class APX_ControlledGrenadeThreat extends Object;

/** Fixed caster position and installed grenade characteristics in meters and HP. */
struct GrenadeEnvelope
{
    var vector Caster;
    var float Throw;
    var float Radius;
    var float Damage;
};

/** A living squadmate's point footprint, including incapacitated allies. */
struct SquadFootprint
{
    var int UnitID;
    var vector Point;
};

var array<GrenadeEnvelope> Envelopes;
var array<SquadFootprint> Squad;
var XComGameStateHistory History;
var XComGameState ObservedFrame;
var int ObservedIndex;

/** Use the same world-length conversion as the loaded cursor and radius. */
private static function vector PositionMeters(TTile Tile)
{
    return `XWORLD.GetPositionFromTileCoordinates(Tile)
        * class'XComWorldData'.const.WORLD_UNITS_TO_METERS_MULTIPLIER;
}

/** Only positive, current observations can produce a defensive candidate. */
function bool IsCurrent()
{
    return History != none && History == `XCOMHISTORY && `XWORLD != none && ObservedFrame != none
        && Envelopes.Length > 0 && History.GetCurrentHistoryIndex() == ObservedIndex
        && History.GetGameStateFromHistory(ObservedIndex) == ObservedFrame;
}

/** Resolve one current hostile with a proven, recoverable change of side.
 * False reports an incomplete read, not an empty grenade inventory.
 */
private function bool CaptureCaster(XComGameState_Unit Observer, XComGameState_Unit Caster)
{
    local array<float> Throws, Radii, Damages;
    local GrenadeEnvelope Envelope;
    local int Index;

    if (Caster == none || !Caster.IsAlive() || Caster.IsIncapacitated()
        || Caster.bRemovedFromPlay || `XWORLD.IsTileOutOfRange(Caster.TileLocation)
        || !class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(Observer, Caster))
        return true;
    if (!class'APX_UnitStats'.static.ReadKnownThrownGrenades(History, ObservedIndex,
        Observer.ObjectID, Caster.ObjectID, Throws, Radii, Damages)
        || Envelopes.Length + Throws.Length > 16)
        return false;
    Envelope.Caster = PositionMeters(Caster.TileLocation);
    for (Index = 0; Index < Throws.Length; ++Index)
    {
        Envelope.Throw = Throws[Index];
        Envelope.Radius = Radii[Index];
        Envelope.Damage = Damages[Index];
        Envelopes.AddItem(Envelope);
    }
    return true;
}

/** Capture from the native squad-visible list and current friendly positions.
 * Never estimate movement, ammunition, AP, targeting legality, or an announced
 * blast. Abort on a stale or oversized snapshot rather than undercount a pair.
 */
function bool Capture(XComGameState_Unit Observer, int HistoryIndex,
    const out array<StateObjectReference> VisibleEnemies)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Soldier, Caster;
    local SquadFootprint Footprint;

    History = none;
    ObservedFrame = none;
    Envelopes.Length = 0;
    Squad.Length = 0;
    if (Observer == none || `XCOMHISTORY == none || `XWORLD == none || VisibleEnemies.Length > 64
        || Observer.GetTeam() != eTeam_XCom || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
        return false;
    History = `XCOMHISTORY;
    ObservedIndex = HistoryIndex;
    ObservedFrame = History.GetGameStateFromHistory(ObservedIndex);
    if (ObservedFrame == none)
        return false;
    foreach VisibleEnemies(Ref)
    {
        Caster = XComGameState_Unit(History.GetGameStateForObjectID(Ref.ObjectID, eReturnType_Reference, HistoryIndex));
        if (!CaptureCaster(Observer, Caster))
        {
            History = none;
            return false;
        }
    }
    if (!IsCurrent())
        return false;
    foreach History.IterateByClassType(class'XComGameState_Unit', Soldier)
    {
        if (Soldier.GetAssociatedPlayerID() != Observer.GetAssociatedPlayerID()
            || Soldier.GetTeam() != eTeam_XCom || !Soldier.IsAlive() || Soldier.bRemovedFromPlay
            || Soldier.IsCivilian() || Soldier.GetMyTemplate() == none || Soldier.GetMyTemplate().bIsCosmetic)
            continue;
        if (Squad.Length >= 12 || Soldier.UnitSize != 1 || `XWORLD.IsTileOutOfRange(Soldier.TileLocation))
        {
            History = none;
            return false;
        }
        Footprint.UnitID = Soldier.ObjectID;
        Footprint.Point = PositionMeters(Soldier.TileLocation);
        Squad.AddItem(Footprint);
    }
    return IsCurrent();
}

/** Test the extended reach required for even one grenade target. */
static function bool InsideGrenadeReach(vector Point, vector Caster, float Throw, float Radius)
{
    return Throw > 0.0 && Radius > 0.0 && VSizeSq(Point - Caster) <= Square(Throw + Radius);
}

/** Rotate the two victims and caster into their common plane. A nearest
 * common center for three distance bounds is in that plane by projection.
 * This reuses the bounded lens test without assuming the victims' floor.
 */
static function bool CanShareGrenade(vector Point, vector Other, vector Caster, float Throw, float Radius)
{
    local vector Separation, RelativeCaster, PlaneOther, PlaneCaster;
    local float DistanceSquared;

    Separation = Other - Point;
    DistanceSquared = VSizeSq(Separation);
    if (DistanceSquared > Square(2.0 * Radius))
        return false;
    if (DistanceSquared == 0.0)
        return InsideGrenadeReach(Point, Caster, Throw, Radius);
    RelativeCaster = Caster - Point;
    PlaneOther.X = Sqrt(DistanceSquared);
    PlaneCaster.X = (RelativeCaster dot Separation) / PlaneOther.X;
    PlaneCaster.Y = Sqrt(FMax(0.0, VSizeSq(RelativeCaster) - Square(PlaneCaster.X)));
    return class'APX_PreContactPoison'.static.CanSharePoisonFieldGeometry(
        vect(0,0,0), PlaneOther, PlaneCaster, true, Radius, Throw);
}

/** Soft risk in nominal damage units. Use the strongest exposure, with a
 * bounded premium when the same throw could also cover a squadmate.
 * Return -1 for a stale snapshot; zero carries no native readiness claim.
 */
function float EstimateRisk(int MovingID, TTile Tile)
{
    local GrenadeEnvelope Envelope;
    local SquadFootprint Footprint;
    local vector Point;
    local float Risk, Damage;

    if (!IsCurrent() || `XWORLD.IsTileOutOfRange(Tile))
        return -1.0;
    Point = PositionMeters(Tile);
    foreach Envelopes(Envelope)
    {
        if (!InsideGrenadeReach(Point, Envelope.Caster, Envelope.Throw, Envelope.Radius))
            continue;
        Damage = Envelope.Damage;
        foreach Squad(Footprint)
        {
            if (Footprint.UnitID != MovingID
                && CanShareGrenade(Point, Footprint.Point, Envelope.Caster, Envelope.Throw, Envelope.Radius))
            {
                Damage *= 1.35;
                break;
            }
        }
        Risk = FMax(Risk, Damage);
    }
    return Risk;
}
