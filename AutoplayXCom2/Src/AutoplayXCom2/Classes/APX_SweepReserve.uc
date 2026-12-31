/** A controller-local allowance for one stalled Sweep turn. Never schedules
 * an order, changes AP or treats a history tick as movement. Survives OFF.
 */
class APX_SweepReserve extends Object;

var private XComGameStateHistory Board;
var privatewrite string LastGate;
var private XComGameState StartFrame, LastFrame, MoveFrame;
var private int BattleID, OwnerID, CoverTurn, LastIndex, MoverID, MoveIndex;
var private int ObservedTurn, ObservedIndex;
var private array<int> Used;
var private TTile Destination;
var private bool bProgress, bRewound;
// Keys are sampled at the first spent reserve of a turn, never on a history tick.
var private string WindowKey, RecentKey, OlderKey;

/** Resolve the tactical anchor even when later frames are on top.
 * A negative index would select the latest frame, so never pass it to the SDK.
 */
private function XComGameState MissionStart(XComGameStateHistory History)
{
    local int FirstIndex;

    if (History == none || History != `XCOMHISTORY)
        return none;
    FirstIndex = History.FindStartStateIndex();
    if (FirstIndex < 0 || FirstIndex > History.GetCurrentHistoryIndex())
        return none;
    return History.GetGameStateFromHistory(FirstIndex);
}

/** Genuine combat interrupts a quiet cycle, without replenishing the allowance. */
function BreakCycle()
{
    RecentKey = "";
    OlderKey = "";
    WindowKey = "";
}

/** Keep all three coordinates. A different storey is a different position. */
private function string Coordinates(TTile Tile)
{
    return ":" $ Tile.X $ "," $ Tile.Y $ "," $ Tile.Z;
}

/** Compare a bounded quiet board, independent of the history or turn number.
 * Include the whole local roster, both navigation goals and each detector.
 * Missing or excessive data cannot prove a repeated position.
 */
function PrepareWindow(TTile Marker, TTile Goal, const out array<StateObjectReference> Contacts)
{
    local XComGameState_Unit UnitState;
    local StateObjectReference Contact;
    local string Key;
    local int Members;

    WindowKey = "";
    if (Board == none || Board != `XCOMHISTORY || Contacts.Length > 64)
        return;
    Key = Coordinates(Marker) $ Coordinates(Goal);
    Members = 0;
    foreach Board.IterateByClassType(class'XComGameState_Unit', UnitState)
    {
        if (!class'APX_SquadPlanner'.static.IsLocalSoldier(UnitState, OwnerID))
            continue;
        ++Members;
        if (Members > 32)
            return;
        Key = Key $ "/s" $ UnitState.ObjectID $ Coordinates(UnitState.TileLocation) $ string(UnitState.IsConcealed());
    }
    foreach Contacts(Contact)
    {
        UnitState = XComGameState_Unit(Board.GetGameStateForObjectID(Contact.ObjectID));
        if (UnitState == none || UnitState.ObjectID != Contact.ObjectID)
            return;
        Key = Key $ "/c" $ Contact.ObjectID $ Coordinates(UnitState.TileLocation);
    }
    if (Members > 0)
        WindowKey = Key;
}

/** Attach to the tactical start state. A new mission gets a new allowance.
 * A rewind on this board or a replaced frame needs fresh movement proof.
 * Only the original player's accepted move can supply that proof.
 */
function Observe(XComGameStateHistory History, XComGameState_BattleData Battle, int PlayerID, int Turn)
{
    local XComGameState_Unit Mover;
    local int Current;
    local XComGameState First;

    First = MissionStart(History);

    if (First == none || Battle == none
        || Battle.ObjectID <= 0 || PlayerID <= 0 || Turn < 1)
        return;
    Current = History.GetCurrentHistoryIndex();
    if (Board != History || StartFrame != First || BattleID != Battle.ObjectID)
    {
        BreakCycle();
        Board = History;
        StartFrame = First;
        BattleID = Battle.ObjectID;
        OwnerID = PlayerID;
        MoveFrame = none;
        LastFrame = none;
        Used.Length = 0;
        CoverTurn = 0;
        ObservedTurn = Turn;
        ObservedIndex = Current;
        bRewound = false;
        bProgress = false;
    }
    if (Board != History || OwnerID != PlayerID || Used.Length == 0)
        return;
    if (Turn < ObservedTurn || Current < ObservedIndex || Current < LastIndex
        || History.GetGameStateFromHistory(LastIndex) != LastFrame)
    {
        bRewound = true;
        bProgress = false;
        MoveFrame = none;
        LastFrame = History.GetGameStateFromHistory(Current);
        LastIndex = Current;
    }
    ObservedTurn = Turn;
    ObservedIndex = Current;
    if (MoveFrame == none || Current <= MoveIndex)
        return;
    Mover = XComGameState_Unit(History.GetGameStateForObjectID(MoverID));
    if (History.GetGameStateFromHistory(MoveIndex) == MoveFrame && Mover != none
        && Mover.ObjectID == MoverID && !Mover.bRemoved && Mover.TileLocation == Destination
        && class'APX_SquadPlanner'.static.IsLocalSoldier(Mover, OwnerID))
    {
        bProgress = true;
        LastFrame = History.GetGameStateFromHistory(Current);
        LastIndex = Current;
    }
    MoveFrame = none;
}

/** Keep only the destination of a successfully submitted movement until
 * the first later committed decision. A refused or zero move never counts.
 */
function NoteMove(int PlayerID, int UnitID, int HistoryIndex, XComGameState Frame, const out array<TTile> Path)
{
    if (Used.Length == 0 || OwnerID != PlayerID || UnitID <= 0 || Frame == none
        || Board == none || Board != `XCOMHISTORY || HistoryIndex < LastIndex
        || Board.GetGameStateFromHistory(HistoryIndex) != Frame
        || Path.Length < 2 || Path[0] == Path[Path.Length - 1])
        return;
    MoverID = UnitID;
    MoveIndex = HistoryIndex;
    MoveFrame = Frame;
    Destination = Path[Path.Length - 1];
}

/** After a submission require a fresh frame, the same turn and a new
 * actor. Verified movement permits another series only on a later turn.
 */
function bool Available(int PlayerID, int Turn, int UnitID, int HistoryIndex, XComGameState_BattleData Battle)
{
    LastGate = "no_board";
    if (Board == none || Board != `XCOMHISTORY)
        return false;
    LastGate = "mission";
    if (Battle == none || BattleID != Battle.ObjectID || StartFrame == none || StartFrame != MissionStart(Board))
        return false;
    LastGate = "owner";
    if (OwnerID != PlayerID || UnitID <= 0)
        return false;
    LastGate = "turn";
    if (Turn < 1)
        return false;
    LastGate = "frame";
    if (HistoryIndex < 0 || HistoryIndex != Board.GetCurrentHistoryIndex()
        || Board.GetGameStateFromHistory(HistoryIndex) == none)
        return false;
    LastGate = "unused";
    if (Used.Length == 0)
        return true;
    LastGate = "replaced";
    if (LastFrame == none || Board.GetGameStateFromHistory(LastIndex) != LastFrame)
        return false;
    if (bProgress && Turn > CoverTurn)
    {
        LastGate = "position_cycle";
        if (WindowKey != "" && (WindowKey == RecentKey || WindowKey == OlderKey))
            return false;
        LastGate = "renewed";
        return true;
    }
    LastGate = "rewound";
    if (bRewound)
        return false;
    LastGate = "same_frame";
    if (HistoryIndex <= LastIndex)
        return false;
    LastGate = "requires_movement";
    if (Turn != CoverTurn)
        return false;
    LastGate = "spent_actor";
    if (Used.Find(UnitID) != INDEX_NONE)
        return false;
    LastGate = "next_actor";
    return true;
}

/** Debit only at the native submission boundary, including refusal. */
function Spend(int Turn, int UnitID, int HistoryIndex)
{
    if (Turn != CoverTurn)
    {
        OlderKey = RecentKey;
        RecentKey = WindowKey;
        Used.Length = 0;
        CoverTurn = Turn;
        bProgress = false;
        bRewound = false;
    }
    Used.AddItem(UnitID);
    ObservedIndex = HistoryIndex;
    ObservedTurn = Turn;
    LastIndex = HistoryIndex;
    LastFrame = Board.GetGameStateFromHistory(HistoryIndex);
}
