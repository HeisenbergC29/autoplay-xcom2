/** Read-only, bounded assessment of a breakable platform and the nearest
 * lower floor. This is a risk comparison, never a forecast of the landing
 * square, the damage roll or the next AI order.
 */
class APX_ChainRisk extends Object
    dependson(XComWorldData, XGTacticalGameCoreNativeBase);

/** A second exposed position increases the cost only when there is a
 * possible radial source. The direct and lower checks may see the same prop.
 */
static function float ChainCost(int DropLevels, int Upper, int Lower, bool bShared)
{
    local float Cost;

    Cost = 0.0;
    if (DropLevels > 1)
        Cost = FMin(24.0, 6.0 * float(DropLevels));
    if (Upper > 0 || Lower > 0)
    {
        Cost += 18.0;
        if (bShared)
            Cost += 12.0;
    }
    return Cost;
}

/** Check a second squad position on the relevant plane within a small
 * XY neighborhood. A nearby soldier is a warning, not a confirmed victim.
 */
private static function bool NearAlly(TTile Site, const out array<TTile> Others)
{
    local TTile MemberTile;

    foreach Others(MemberTile)
    {
        if (MemberTile.Z == Site.Z && Square(float(MemberTile.X - Site.X))
            + Square(float(MemberTile.Y - Site.Y)) <= 9.0)
            return true;
    }
    return false;
}

/** Return -1 for an unresolved inspection. Only inspect the lower floor
 * under a destructible tile. At most two 3 by 3 prop samples per call.
 */
static function float Exposure(XComGameState_Unit Soldier, TTile Tile, const out array<TTile> Others)
{
    local TTile Below;
    local int Upper, Lower, Levels;
    local bool bShared;

    if (Soldier == none || `XWORLD == none || !class'APX_FullIntel'.static.CanPlanAtTile(Soldier, Tile))
        return -1.0;
    Upper = class'APX_ConeTerrain'.static.AdjacentBlast(Tile);
    if (Upper < 0)
        return -1.0;
    bShared = Upper > 0 && NearAlly(Tile, Others);
    if (`XWORLD.TileHasFloorThatIsDestructible(Tile))
    {
        Below = Tile;
        Below.Z = class'APX_ConeTerrain'.static.FloorBelow(Soldier, Tile);
        if (Below.Z < 0)
            return -1.0;
        Levels = Tile.Z - Below.Z;
        Lower = class'APX_ConeTerrain'.static.AdjacentBlast(Below);
        if (Lower < 0)
            return -1.0;
        if (Lower > 0 && NearAlly(Below, Others))
            bShared = true;
    }
    return ChainCost(Levels, Upper, Lower, bShared);
}

/** Require a verified world-damaging strike on this floor. A positive
 * XY envelope can justify caution even if the exact approach path is unknown.
 */
static function bool Threatened(XComGameState_Unit Soldier, int TargetID,
    const out array<StateObjectReference> Enemies)
{
    local XComGameState_Unit Enemy;

    if (Soldier == none || `XCOMHISTORY == none || TargetID <= 0
        || Enemies.Find('ObjectID', TargetID) == INDEX_NONE)
        return false;
    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetID));
    return Enemy != none && Enemy.ObjectID == TargetID && Enemy.IsMeleeOnly()
        && Enemy.TileLocation.Z == Soldier.TileLocation.Z
        && class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, Enemies)
        && class'APX_ConeTerrain'.static.LandingWitness(Enemy, Soldier.TileLocation) == 2;
}

/** Read the platform once for a routine blue reposition. Reuse the
 * movement planner's reach table. No extra pathfinding is requested.
 */
static function float EscapeWeight(XComGameState_Unit Soldier, const out array<StateObjectReference> Enemies,
    const out array<float> Reaches)
{
    local StateObjectReference Ref;
    local int Index;
    local array<TTile> Others;
    local float Cost;

    if (Soldier == none || Enemies.Length == 0 || Enemies.Length > 12 || Enemies.Length != Reaches.Length
        || Soldier.NumActionPoints('standard') < 2 || Soldier.IsConcealed())
        return 0.0;
    Index = 0;
    foreach Enemies(Ref)
    {
        if (Reaches[Index] > 0.0 && Threatened(Soldier, Ref.ObjectID, Enemies))
        {
            class'APX_MissionPlanner'.static.CollectRallyPositions(Soldier, Others);
            Cost = Exposure(Soldier, Soldier.TileLocation, Others);
            if (Cost >= 24.0)
                return FMin(18.0, Cost * 0.5);
            return 0.0;
        }
        Index += 1;
    }
    return 0.0;
}

/** Require separation from every still-relevant melee source. Do not
 * rely on a height change, a failed path search or a blocked line of sight.
 */
static function bool OutsideReach(TTile Tile, const out array<StateObjectReference> Enemies,
    optional const out array<float> Reaches)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local int Index;
    local float Reach;

    if (`XCOMHISTORY == none || Enemies.Length == 0 || (Reaches.Length > 0 && Reaches.Length != Enemies.Length))
        return false;
    Index = -1;
    foreach Enemies(Ref)
    {
        Index += 1;
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none || Enemy.ObjectID != Ref.ObjectID)
            return false;
        if (!Enemy.IsMeleeOnly())
            continue;
        if (Reaches.Length > 0)
            Reach = Reaches[Index];
        else
            Reach = class'APX_MissionPlanner'.static.GetMeleeThreatReach(Enemy);
        if (Reach <= 0.0 || Square(float(Tile.X - Enemy.TileLocation.X))
            + Square(float(Tile.Y - Enemy.TileLocation.Y)) <= Square(Reach))
            return false;
    }
    return true;
}
