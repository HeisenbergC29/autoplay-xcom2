"""Run the actual concealed opening selection with controlled native WOTC facts."""
import re
from types import SimpleNamespace as Record
import unittest
from unittest.mock import Mock

from test_live_unit_stats import UCArray, translate_body
from test_squad_ambush import CLASSES, SQUAD
from test_ui_gating import CHECKS, function_body

SOURCE = CHECKS.without_comments(SQUAD.read_text(encoding='utf-8-sig'))
CONTROLLER = CHECKS.without_comments((CLASSES / 'APX_Controller.uc').read_text(encoding='utf-8-sig'))
MISSION = CHECKS.without_comments((CLASSES / 'APX_MissionPlanner.uc').read_text(encoding='utf-8-sig'))


def reference(object_id):
    """Use native object references for owners, weapons and targets."""
    return Record(ObjectID=object_id)


def target(object_id, additional=()):
    """Represent the native primary and additional targets independently."""
    return Record(PrimaryTarget=reference(object_id), AdditionalTargets=UCArray(additional))


def convert_out_calls(body):
    """Adapt UE3 scalar references and preserve the original call order and flags."""
    body = body.replace('if (bCoordinateOpening)\n    {', '''if (bCoordinateOpening)
    {
        AmbushUnit = none; AmbushAction = none; AmbushTargetIndex = -1; AmbushScore = 0;
        AmbushReadiness = "";''')
    body = re.sub(r'if \(class\x27APX_SquadPlanner\x27\.static\.(ChoosePreparation\(PlayerRef.*?AmbushReadiness, RevealMap\))\s*&&',
                  r'Found, AmbushUnit, AmbushAction, AmbushTargetIndex, AmbushPath, AmbushScore, RemainingConcealmentChecks, RemainingContactLOS, AmbushReadiness = APX_SquadPlanner_static.\1; if (Found &&',
                  body, flags=re.S)
    body = re.sub(r'FindOverwatch\(Soldier, CandidateAction, SelfIndex, PointCost, Enemy\)',
                  r'ReadArm(\g<0>)', body)
    body = body.replace('ArmAction = CandidateAction;', 'ArmAction = ArmProbe.action;').replace('ArmIndex = SelfIndex;', 'ArmIndex = ArmProbe.index;')
    body = re.sub(r'CollectAmbushMoveShots\([^;]+\);', r'MoveShots, Role = \g<0>', body)
    body = body.replace('ProbeStatus = ReadAmbushVisibility(', 'ProbeStatus, RemainingLOS = ReadAmbushVisibility(')
    body = body.replace('Shot = ReadAmbushMoveLane(', 'Shot, RemainingLOS, ProbeStatus = ReadAmbushMoveLane(')
    body = re.sub(r'if \(!((?:ChoosePreparationMove)\(.*?MoveReason, Reveal\))\s*\|\|',
                  r'Moved, PreparedPath, RemainingConcealmentChecks, RemainingLOS, MoveReason = \1; if (!Moved ||',
                  body, flags=re.S)
    body = body.replace("PreparedUnit = RepairOpening(",
                        "PreparedUnit, PreparedPath, RemainingConcealmentChecks, RemainingLOS, MoveReason = RepairOpening(")
    body = re.sub(r"if \(Shots.Length == 0 \|\| !(ChoosePreparationMove\(.*?Reason, Reveal\))\)",
                  r"if (Shots.Length == 0) continue; Moved, Path, RemainingConcealmentChecks, RemainingLOS, Reason = \1; if (!Moved)",
                  body, flags=re.S)
    body = body.replace("new class'APX_ContactEnvelope'", "NewFields()")
    body = body.replace("for (Index = Shots.Length - 1; Index >= 0; --Index)", "for Index in range(Shots.Length - 1, -1, -1)")
    body = body.replace("Shots.Remove(Index, 1)", "Shots.pop(Index)")
    return body


def bind(function, parameters, body, environment, scalar_outputs=()):
    """Translate the production source, providing Unreal default values and explicit out returns."""
    body = convert_out_calls(body)
    body = re.sub(r"class'([\w]+)'\.(static|default)\.", r'\1_\2.', body)
    body = re.sub(r"class'([\w]+)'", r"'\1'", body)
    body = body.replace("foreach `XCOMHISTORY.IterateByClassType('XComGameState_Unit', Soldier)",
                        'foreach XCOMHISTORY.Roster(Soldier)')
    body = re.sub(r'([\w.]+)\(\)\s*\.\s*(\w+)', r'\1().\2', body)
    body = re.sub(r'foreach (\w+)\.(\w+)\(\)\.(\w+)\((\w+)\)',
                  r'Conditions = \1.\2().\3; foreach Conditions(\4)', body)
    body = re.sub(r'\)\.\s+ValidatePrimaryTargetOptionFromRemoteLocation',
                  r').ValidatePrimaryTargetOptionFromRemoteLocation', body)
    body = re.sub(r'local (\S+) ([^;]+);', lambda m: ''.join(
        f'{name.strip()} = ' + ('UCArray()' if m[1].startswith('array<') else {
            'int': '0', 'float': '0.0', 'string': '""', 'bool': 'false',
            'GameRulesCache_VisibilityInfo': 'Record()', 'GameRulesCache_Unit': 'Record()',
        }.get(m[1], 'none')) + ';' for name in m[2].split(',')), body)
    body = body.replace('for (Index = 0; Index < Candidate.AvailableTargets.Length; ++Index)',
                        'for Index in range(Candidate.AvailableTargets.Length)')
    body = body.replace('for (Index = MoveShots.Length - 1; Index >= 0; --Index)',
                        'for Index in range(MoveShots.Length - 1, -1, -1)')
    body = body.replace('for (Sample = 0; Sample < SampleCount; ++Sample)', 'for Sample in range(SampleCount)')
    body = body.replace('for (Step = 1; Step < Path.Length; ++Step)', 'for Step in range(1, Path.Length)')
    for index, limit in [('TypeIndex', 'APCost.AllowedTypes.Length'), ('PointIndex', 'Points.Length')]:
        body = body.replace(f'for ({index} = 0; {index} < {limit}; ++{index})', f'for {index} in range({limit})')
    body = body.replace('Index = Sample * Max(0, Tiles.Length - 1) / Max(1, SampleCount - 1)',
                        'Index = Sample * Max(0, Tiles.Length - 1) // Max(1, SampleCount - 1)')
    body = body.replace('--RemainingLOS;', 'RemainingLOS -= 1;')
    body = body.replace('Evidence $=', 'Evidence +=')
    body = body.replace("OtherMovers.InsertItem(", "OtherMovers.insert(")
    body = body.replace('MoveShots.Remove(Index, 1)', 'MoveShots.pop(Index)')
    body = body.replace('Shot.GetValidWeaponRange(MinRange, MaxRange);',
                        'MinRange, MaxRange = Shot.GetValidWeaponRange(MinRange, MaxRange);')

    def strings(match):
        """Preserve real diagnostic field order and spacing."""
        pieces = re.split(r'\s*([@$])\s*', match[2])
        result = f'string({pieces[0]})'
        for operator, value in zip(pieces[1::2], pieces[2::2], strict=True):
            result += (' + " " + ' if operator == '@' else ' + ') + f'string({value})'
        return match[1] + result

    body = re.sub(r'((?:\breturn\s+|\b[A-Z]\w*\s*\+?=(?!=)\s*))([^;{}]*?[@$][^;{}]*)(?=;)', strings, body)
    body = re.sub(r'((?:Marker|QueueRoutineOverwatchMarker)\("[^"]+",\s*)(.*?)(?=\)\s*;)',
                  strings, body, flags=re.S)
    if scalar_outputs:
        if function == 'CollectAmbushMoveShots':
            body = body + '\nreturn;'
            body = body.replace('return;', 'return ' + ', '.join(scalar_outputs) + ';')
        else:
            body = re.sub(r'\breturn ([^;]+);', r'return \1, ' + ', '.join(scalar_outputs) + ';', body)
    program = f'def {function}({parameters}):\n' + translate_body(body)
    exec(compile(program, function, 'exec'), environment)
    return environment[function]


class AmbushFixture:
    """Control current legal targets, typed points, hazards and each native path and LOS read."""

    def __init__(self):
        """Install the real squad methods and controller selection over small SDK doubles."""
        self.opener, self.rear, self.ally = [self.unit(unit_id) for unit_id in range(1, 4)]
        self.enemy = self.unit(90, owner=3)
        self.objects = {unit.ObjectID: unit for unit in (self.opener, self.rear, self.ally, self.enemy)}
        self.caches = {unit_id: UCArray() for unit_id in range(1, 4)}
        self.markers = []
        self.builds = []
        self.los_reads = []
        self.points_after = ['standard']
        self.phase = 'setup'
        self.reaction_limit = 3
        self.reactions_ordered = 0
        self.delayed_hazard = None
        self.ready_objective = False
        self.deadline = False
        self.block_dispatch = False
        self.overwatch_safe = True
        self.unsafe = False
        self.path_cost = {'start': 0, 'step': 5, 'destination': 8}
        self.los = (True, True, True)
        self.world = Record(Roster=[self.opener, self.rear, self.ally, self.enemy],
                            GetGameStateForObjectID=self.objects.get, GetCurrentHistoryIndex=lambda: 18)
        self.rules = Record(GetGameRulesCache_Unit=self.get_cache,
                            VisibilityMgr=Record(GetVisibilityInfoFromRemoteLocation=self.get_visibility))
        self.hazard = Record(HasBlockingHazard=lambda *_: False)
        self.defaults = Record(MaxPreparationActionsPerTurn=6, MaxCandidateTiles=8)
        self.mission = Record(
            GetImmediateThreats=lambda _, enemies: enemies.append(reference(90)),
            GetVisibleThreats=lambda *_: None, GetMeleeThreatReaches=lambda *_: None,
            GetThreatWeights=lambda *_: None, HasLegalMove=lambda _: True,
            ChooseRoutePrefix=lambda *_: False, NearestSupportDistance=lambda *_: 3,
            IsSupportedAdvanceDestination=lambda *_: True, ExposureRisk=lambda *_: 0,
            PositionScore=lambda *_: 6, HasActiveMissionDeadline=lambda: self.deadline,
            HasBleedingSquadmate=lambda _: False, ShouldEvacuate=lambda _: False,
            ActionPointsAfterBlueMove=self.blue_points)
        self.combat = Record(
            IsReclaimableControlledSquadmate=lambda *_: False,
            IsVisibleHostile=lambda _, enemy, visible: visible.Find('ObjectID', enemy.ObjectID) >= 0,
            IsCurrentReactionTarget=lambda _, shot, *args: shot.current_lane,
            FindSelfTarget=lambda action, unit_id: next((i for i, t in enumerate(action.AvailableTargets)
                                                        if t.PrimaryTarget.ObjectID == unit_id), -1),
            ResolveStockReactionShot=lambda _, ability: getattr(ability, 'reaction', None))
        self.environment = dict(
            APX_FullIntel_default=Record(EnableFullIntel=False), ContactSnapshotUnits=UCArray(), FocusHistoryIndex=18,
            XCOMHISTORY=self.world, TACTICALRULES=self.rules, APX_MissionPlanner_static=self.mission,
            APX_CombatPlanner_static=self.combat, APX_HazardKnowledge_static=self.hazard, default=self.defaults,
            APX_SquadPlanner_default=self.defaults,
            APX_CombatPlanner_default=Record(SupportAbilities=UCArray(['AidProtocol']),
                                             OverwatchAbilities=UCArray(['Overwatch', 'LongWatch'])),
            X2CharacterTemplateManager_default=Record(OverwatchReserveActionPoint='ow',
                                                       PistolOverwatchReserveActionPoint='pistol'),
            Helpers_static=Record(IsUnitInRangeFromLocations=lambda *args: args[-2] <= 12 <= args[-1]),
            X2AbilityCost_ActionPoints=lambda cost: cost if cost.kind == 'ap' else None,
            X2AbilityCost_Ammo=lambda cost: cost if cost.kind == 'ammo' else None,
            X2AbilityTarget_Single=lambda style: style if style is not None else None,
            X2AbilityToHitCalc_StandardAim=lambda calc: calc,
            X2Condition_Visibility=lambda condition: None, XComGameState_Ability=lambda ability: ability,
            XComGameState_Unit=lambda unit: unit, XComGameState_Effect=lambda effect: effect,
            XGUnit=lambda visualizer: visualizer,
            Min=min, Max=max, FMax=max, Square=lambda value: value * value, Clamp=lambda val, low, high: max(low, min(high, val)),
            INDEX_NONE=-1, eTeam_XCom=1, eHostility_Offensive='attack', string=str,
            Record=Record, UCArray=UCArray, METERSTOUNITS=lambda radius: radius,
            PreparationPathIsSafe=lambda *_: not self.unsafe,
            ReadArm=self.record_arm, ArmProbe=Record(),
        )
        self.squad = Record()
        for name, args, outputs in (
            ('CanPrepare', 'bSquadConcealed,bOffensive,PreparationCount,PreparationLimit', ()),
            ('IsLocalSoldier', 'UnitState,PlayerID', ()), ('SquadIsConcealed', 'PlayerID', ()),
            ('OpeningReactionReserveReady', 'OrdinaryPoints,PistolPoints,bOrdinaryShotAffordable,bPistolShotAffordable', ()),
            ('HasAffordableOpeningReaction', 'Soldier,AbilityName,Enemy=None', ()),
            ('HasReadyOpeningOverwatch', 'Soldier,Enemy=None', ()),
            ('IsAmbushReactionTarget', 'Shot,Soldier,Enemy', ()),
            ('HasAmbushShotAmmo', 'Soldier,Shot,bRequireStockPair=False', ()),
            ('IsAmbushDirectShot', 'AbilityName', ()),
            ('SingleAmbushTargetID', 'Action,TargetIndex', ()),
            ('ReadAmbushTarget', 'Opener,OpeningAction,OpeningTargetIndex', ()),
            ('ReadAmbushCurrentRole', 'Soldier,Opener,Enemy,Cache', ()),
            ('FindOverwatch', 'Soldier,Action,TargetIndex,PointCost,Enemy=None,Opening=None,ReactionValue=0.0,WeaponID=0',
             ('Action', 'TargetIndex', 'PointCost')),
            ('AmbushMoveTargetAllowed', 'Shot,Soldier,Enemy', ()),
            ('CollectAmbushMoveShots', 'Soldier,Enemy,Cache,bCanArm,Shots,Reason', ('Shots', 'Reason')),
            ('ReadAmbushVisibility', 'Soldier,Enemy,Tile,RemainingLOS', ('RemainingLOS',)),
            ('AmbushRangeBlock', 'Shot,Soldier,Enemy,Tile', ()),
            ('ReadAmbushMoveLane', 'Soldier,Enemy,Tile,Shots,RemainingLOS,ProbeStatus', ('RemainingLOS', 'ProbeStatus')),
            ('PreparationRiskAllowed', 'CurrentRisk,CandidateRisk', ()),
            ('ReadAmbushReactionConcealment', 'Soldier', ()),
            ('AmbushExclusion', 'Soldier', ()),
            ('ReviewReveal', 'Opener,Action,TargetIndex,KnownUnits,bComplete,HistoryIndex', ()),
            ('ChoosePreparationMove', 'Soldier,Opener,Enemy,Shots,Path,RemainingConcealmentChecks,RemainingLOS,Reason,Reveal=None',
             ('Path', 'RemainingConcealmentChecks', 'RemainingLOS', 'Reason')),
            ('RepairOpening', 'Reveal,Opener,OpeningAbilityID,Enemy,HistoryIndex,Path,RemainingConcealmentChecks,RemainingLOS,Reason',
             ('Path', 'RemainingConcealmentChecks', 'RemainingLOS', 'Reason')),
            ('ChoosePreparation', 'PlayerID,Opener,PreparedUnit,PreparedAction,PreparedTargetIndex,PreparedPath,'
             'PreparedScore,bSquadOverwatchSafe,RemainingConcealmentChecks,OpeningAction,OpeningTargetIndex,OpenReason,ReactionLimit,RemainingLOS,Evidence,Reveal=None',
             ('PreparedUnit', 'PreparedAction', 'PreparedTargetIndex', 'PreparedPath', 'PreparedScore',
              'RemainingConcealmentChecks', 'RemainingLOS', 'Evidence')),
        ):
            setattr(self.squad, name, bind(name, args, function_body(SOURCE, name), self.environment, outputs))
        self.environment['APX_SquadPlanner_static'] = self.squad
        for name, args in [('CanAttackWithActionPoints', 'Ability,UnitState,Points'),
                           ('ReadDetonationPathAP', 'Cache,Path,Mobility,MaxAP,CacheLimit=0')]:
            setattr(self.mission, name, bind(name, args, function_body(MISSION, name), self.environment))
        self.opener_ability, self.opening = self.ability(self.opener, 'StandardShot', [90])

    def unit(self, unit_id, owner=1):
        """Create a local or hostile unit with independent AP, availability and position."""
        tile = Record(Key='start', Z=0, UnitID=unit_id)
        unit = Record(ObjectID=unit_id, UnitSize=1, TileLocation=tile, bRemovedFromPlay=False,
                      ap=2, disabled=False, reserve=[], installed={},
                      individually_concealed=True, AffectedByEffects=UCArray())
        unit.GetAssociatedPlayerID = lambda: owner
        unit.GetTeam = lambda: owner
        unit.GetReference = lambda: reference(unit_id)
        unit.GetMyTemplate = lambda: Record(bIsCosmetic=False)
        unit.IsAlive = lambda: True
        unit.IsCivilian = lambda: False
        unit.IsIncapacitated = lambda: False
        unit.IsAbleToAct = lambda: not unit.disabled
        unit.IsSquadConcealed = lambda: True
        unit.IsConcealed = lambda: True
        unit.IsIndividuallyConcealed = lambda: unit.individually_concealed
        unit.GetVisibilityRadius = lambda: 25
        unit.NumActionPoints = lambda: unit.ap
        unit.NumAllReserveActionPoints = lambda: len(unit.reserve)
        unit.NumReserveActionPoints = lambda name: unit.reserve.count(name)
        unit.FindAbility = lambda name: reference(unit.installed.get(name, 0))
        unit.GetVisualizer = lambda: Record(GetMobility=lambda: 10, m_kReachableTilesCache=Record(
            UpdateTileCacheIfNeeded=lambda: None,
            GetAllPathableTiles=lambda tiles, _: tiles.extend([Record(Key='destination', Z=0)]),
            GetPathCostToTile=lambda pos: self.path_cost[pos.Key],
            BuildPathToTile=lambda pos, path: self.build_path(unit, pos, path)))
        return unit

    def concealment_effect(self, unit, retains=False, missing=None):
        """Attach an active native effect, optionally leaving its state or template unreadable."""
        effect_id = 900 + 10 * len(unit.AffectedByEffects) + unit.ObjectID
        unit.AffectedByEffects.AddItem(reference(effect_id))
        if missing == 'state':
            return None
        template = Record(RetainIndividualConcealment=Mock(return_value=retains))
        effect = Record(bRemoved=False, GetX2Effect=lambda: None if missing == 'template' else template)
        self.objects[effect_id] = effect
        return effect

    def ability(self, unit, name, targets=(), code='AA_Success', ap=1, ammo=True, allowed=('standard',)):
        """Install the exact template, costs, and legal targets supplied by the native fixture."""
        object_id = len(self.objects) + 100
        template = Record(Hostility='attack', AbilityToHitCalc=Record(bMeleeAttack=False),
                          AbilityTargetStyle=Record(Class='X2AbilityTarget_Single',
                                                    ValidatePrimaryTargetOptionFromRemoteLocation=lambda *_: True),
                          CheckShooterConditions=lambda *_: 'AA_Success', AbilityTargetConditions=UCArray(),
                          AbilityCosts=UCArray([
                              Record(kind='ap', AllowedTypes=UCArray(allowed), GetPointCost=lambda *_: ap),
                              Record(kind='ammo', CanAfford=lambda *_: 'AA_Success' if ammo else 'AA_NoAmmo'),
                          ]), CanAfford=lambda *_: 'AA_Success' if ammo else 'AA_NoAmmo')
        ability = Record(ObjectID=object_id, bRemoved=False, OwnerStateObject=reference(unit.ObjectID), SourceWeapon=reference(70),
                         GetSourceWeapon=lambda: object(), GetMyTemplate=lambda: template,
                         GetMyTemplateName=lambda: name, GetValidWeaponRange=lambda *_: (0, 0), current_lane=True)
        self.objects[object_id] = ability
        unit.installed[name] = object_id
        action = Record(AbilityObjectRef=reference(object_id), AvailableCode=code, bInputTriggered=True,
                        bFreeAim=False, AvailableTargets=UCArray(target(i) for i in targets))
        if unit.ObjectID in self.caches:
            self.caches[unit.ObjectID].append(action)
        return ability, action

    def get_cache(self, unit, result):
        """Expose missing caches separately from empty authoritative target lists."""
        result.UnitObjectRef = unit
        result.LastUpdateHistoryIndex = self.world.GetCurrentHistoryIndex()
        result.AvailableActions = self.caches.get(unit.ObjectID)
        return result.AvailableActions is not None

    def blue_points(self, _, points):
        """Return the typed native AP remaining after the blue move."""
        points.extend(self.points_after)
        return True

    def get_visibility(self, unit, tile, enemy, result):
        """Record the exact remote target and return separately controlled LOS and peek facts."""
        self.los_reads.append((unit, tile.Key, enemy))
        valid, visible, direct = self.los
        result.bClearLOS = visible
        result.bVisibleDefaultToDefault = direct
        result.bBeyondSightRadius = False
        result.bConcealedTrace = False
        result.DefaultTargetDist = 3
        return valid

    def build_path(self, unit, tile, path):
        """Use independently priced intermediate steps to detect a missed native path cost."""
        self.builds.append(unit.ObjectID)
        path.extend([unit.TileLocation, Record(Key='step', Z=0), tile])
        return True

    def record_arm(self, result):
        """Adapt scalar out parameters from the actual FindOverwatch implementation."""
        found, self.environment['ArmProbe'].action, self.environment['ArmProbe'].index, _ = result
        return found

    def select(self, preparations=0, complete=True, reserve=8):
        """Run the controller's actual dispatch selection and return the selected order and evidence."""
        decision = function_body(CONTROLLER, 'MakeDecision')
        start = decision.index('if (bHavePlan && !bMove && BestUnit != none && BestUnit.IsConcealed())')
        end = decision.index('    if (FocusBattle != none', start)
        self.environment.update(
            bHavePlan=True, bArea=False, bMove=False, bCoordinateOpening=False,
            bSquadOverwatchSafe=self.overwatch_safe, bPatrolActive=True, CoordinateConcealedAmbush=True,
            PatrolAmbushPlanner=Record(CurrentPhase=lambda: self.phase, CurrentGroupID=lambda: 21,
                                      MaxReactionSupport=self.reaction_limit, OrderedReactions=self.reactions_ordered,
                                      ChooseReactionSupport=Mock(side_effect=AssertionError('second coordinator'))),
            DetonationHazards=Record(ReadDelayedRisk=lambda tile, *_: 5 if tile.UnitID == self.delayed_hazard else 0),
            DetonationDecisionHistory=18, AmbushPreparationActions=preparations,
            MissionRecorder=Record(Marker=lambda *data: self.markers.append(data),
                QueueRoutineOverwatchMarker=lambda *data: self.markers.append(data)),
            PlayerRef=reference(1), CanUseMove=lambda *_: not self.block_dispatch,
            CanUseAction=lambda *_: not self.block_dispatch, AllowsDetonationPreparation=lambda *_: not self.unsafe,
            RoutineOverwatch=Record(ExcludeFromStreak=lambda: None), bSelectedRoute=False)
        patrol = (CLASSES / 'APX_PatrolAmbushPlanner.uc').read_text(encoding='utf-8-sig')
        self.environment.update(MaxReactionSupport=self.reaction_limit, OrderedReactions=self.reactions_ordered)
        self.environment['PatrolAmbushPlanner'].OpeningReactionSlots = bind(
            'OpeningReactionSlots', '', function_body(patrol, 'OpeningReactionSlots'), self.environment)
        bind('HasAmbushStationaryHazard', 'Soldier',
             function_body(CONTROLLER, 'HasAmbushStationaryHazard'), self.environment)
        bind('AmbushOpeningReason', 'Opener,bCompleteSnapshot,bUrgentHeal,bReadyObjective,CivilianMargin',
                      function_body(CONTROLLER, 'AmbushOpeningReason'), self.environment)
        args = ('BestUnit,BestAction,BestTargetIndex,BestPath,BestLocations,AmbushPath,RemainingContactLOS,'
                'RemainingConcealmentChecks,AmbushPreparationActions,bContactSnapshotComplete,'
                'bSquadUrgentHealAvailable,bAnyReadyObjective,CivilianMargin,bMove,bArea')
        run = bind('Select', args, 'RevealMap = none;' + decision[start:end] +
                   'return BestUnit, BestAction, BestTargetIndex, BestPath, AmbushPreparationActions;',
                   self.environment)
        result = run(self.opener, self.opening, 0, UCArray(), UCArray(), UCArray(), reserve, 8,
                     preparations, complete, False, self.ready_objective, -1, False, False)
        self.assert_marker_kind()
        return (*result, self.markers[-1][1])

    def assert_marker_kind(self):
        """Require the real decision to report readiness alongside the selected order."""
        if not self.markers or self.markers[-1][0] != 'ambush_readiness':
            raise AssertionError('missing ambush_readiness outcome')


class AmbushReadinessTests(unittest.TestCase):
    """Check real planner/dispatch decisions and the independent native eligibility gates."""

    def test_only_one_blue_correction_opens_a_lane_to_the_selected_target(self):
        """Stage one soldier for exactly the selected hostile even when two soldiers could search."""
        f = AmbushFixture()
        f.ability(f.rear, 'StandardShot', code='AA_NoTargets')
        f.ability(f.ally, 'StandardShot', [91])
        unit, action, index, path, preparations, evidence = f.select()
        self.assertIs(unit, f.rear)
        self.assertEqual(preparations, 1)
        self.assertEqual([tile.Key for tile in path], ['start', 'step', 'destination'])
        self.assertEqual(f.los_reads, [(2, 'destination', 90)])
        self.assertEqual(f.builds, [2])
        self.assertIn('target=90 available=3 ready=1', evidence)
        self.assertIn('move_role=move:StandardShot selection=correction', evidence)

    def test_later_shooter_can_stage_after_unreachable_first(self):
        """One unreachable candidate must not prevent a later legal correction."""
        f = AmbushFixture()
        f.ability(f.rear, "StandardShot", code="AA_NoTargets")
        f.ability(f.ally, "StandardShot", code="AA_NoTargets")
        f.rear.GetVisualizer = lambda: None
        unit, _, _, path, preparations, evidence = f.select()
        self.assertIs(unit, f.ally)
        self.assertEqual(preparations, 1)
        self.assertEqual([3], f.builds)
        self.assertTrue(path)
        self.assertIn("move:3", evidence)

    def test_no_gain_at_cover_or_with_a_path_that_costs_two_ap(self):
        """Reject a peek-only tile and an intermediate step outside the blue range."""
        for grazed, step, evidence in [(False, 5, 'no_safe_lane'), (True, 16, 'no_safe_lane')]:
            with self.subTest(direct=grazed, step_cost=step):
                f = AmbushFixture()
                f.los = (True, True, grazed)
                f.path_cost['step'] = step
                f.ability(f.rear, 'StandardShot', [91])
                unit, action, index, path, preparations, text = f.select()
                self.assertIs(action, f.opening)
                self.assertEqual((unit, index, path, preparations), (f.opener, 0, [], 0))
                self.assertIn(evidence, text)

    def test_sniper_rifle_and_long_watch_need_native_typed_post_move_ap(self):
        """Test the native costs of the rifle and Long Watch independently of nominal AP count."""
        for remaining in [('standard',), ('move_only', 'move_only')]:
            with self.subTest(remaining=remaining):
                f = AmbushFixture()
                f.points_after = list(remaining)
                f.ability(f.rear, 'SniperStandardFire', [91], ap=2)
                arm, _ = f.ability(f.rear, 'LongWatch', [2], ap=2)
                arm.reaction, _ = f.ability(f.rear, 'LongWatchShot', code='AA_Unavailable')
                arm.reaction.current_lane = False
                self.assertIs(f.select()[1], f.opening)
                self.assertIn('unit=2:post_move_ap', f.markers[-1][1])
                self.assertEqual(f.los_reads, [])

    def test_native_support_and_exact_reaction_are_ready_without_a_move(self):
        """Count legal support and ordinary reaction reserves as participation."""
        f = AmbushFixture()
        f.ability(f.rear, 'AidProtocol', [1])
        f.ability(f.rear, 'StandardShot', [91])
        f.ally.ap = 0
        f.ally.reserve = ['ow']
        f.ability(f.ally, 'LongWatchShot', code='AA_Unavailable')
        self.assertIs(f.select()[1], f.opening)
        text = f.markers[-1][1]
        self.assertIn('available=3 ready=3 unknown=0', text)
        self.assertIn('unit=2:support:AidProtocol unit=3:reaction_reserved', text)
        self.assertEqual(f.los_reads, [])

    def test_current_arm_must_have_a_funded_reaction_on_this_exact_hostile(self):
        """Feed native arming a known line and ammunition before it can win the decision."""
        for ammo, lane, selected in [(True, True, 2), (False, True, 1), (True, False, 1)]:
            with self.subTest(ammo=ammo, lane=lane):
                f = AmbushFixture()
                arm, arm_action = f.ability(f.rear, 'Overwatch', [2], ap=2)
                arm.reaction, _ = f.ability(f.rear, 'OverwatchShot', code='AA_Unavailable', ammo=ammo)
                arm.reaction.current_lane = lane
                unit, action, *_ = f.select()
                self.assertEqual(unit.ObjectID, selected)
                self.assertIs(action, arm_action if selected == 2 else f.opening)

    def test_disabled_unit_and_unavailable_cache_are_distinct(self):
        """Report incapacitation separately from an unreadable action cache."""
        f = AmbushFixture()
        f.rear.disabled = True
        f.caches[3] = None
        self.assertIs(f.select()[1], f.opening)
        self.assertIn('available=1 ready=1 unknown=1', f.markers[-1][1])
        self.assertIn('unit=2:unavailable:disabled unit=3:unknown:action_cache outcome=incomplete', f.markers[-1][1])

    def test_urgency_forced_contact_window_and_incomplete_snapshot_keep_opener(self):
        """Exercise each opening gate with a move that would otherwise qualify."""
        for attribute, value, options, expected in [
            ('deadline', True, {}, 'pressure'), ('ready_objective', True, {}, 'pressure'),
            ('phase', 'contact', {}, 'forced_contact'), ('phase', 'abort', {}, 'window_closed'),
            ('phase', 'setup', {'preparations': 6}, 'window_closed'),
            ('phase', 'setup', {'complete': False}, 'incomplete_contact'),
            ('phase', 'setup', {'reserve': 0}, 'route_los_unavailable'),
        ]:
            with self.subTest(attribute=attribute, expected=expected):
                f = AmbushFixture()
                setattr(f, attribute, value)
                f.ability(f.rear, 'StandardShot', [91])
                self.assertIs(f.select(**options)[1], f.opening)
                self.assertEqual(f.los_reads, [])
                self.assertIn(expected, f.markers[-1][1])

    def test_native_dispatch_rejection_preserves_opener_and_reports_selection(self):
        """Preserve the selected native action when final movement validation refuses a proposal."""
        f = AmbushFixture()
        f.block_dispatch = True
        f.ability(f.rear, 'StandardShot', [91])
        self.assertIs(f.select()[1], f.opening)
        self.assertIn('move_role=move:StandardShot selection=opening', f.markers[-1][1])

    def test_compound_or_nonvisible_opening_cannot_prepare(self):
        """Only a single current visible hostile can anchor a preparation move."""
        for compound in (True, False):
            with self.subTest(compound=compound):
                f = AmbushFixture()
                f.opening.AvailableTargets[0] = target(90, [reference(91)]) if compound else target(3)
                f.ability(f.rear, 'StandardShot', [91])
                self.assertIs(f.select()[1], f.opening)
                self.assertIn('opening_data_unavailable', f.markers[-1][1])

    def test_exact_native_shot_is_ready_even_when_other_enemy_has_the_first_target(self):
        """Search the native action list for the opener’s target, wherever it appears."""
        f = AmbushFixture()
        f.ability(f.rear, 'StandardShot', [91, 90])
        self.assertIs(f.select()[1], f.opening)
        self.assertIn('ready=2', f.markers[-1][1])
        self.assertIn('unit=2:shot:StandardShot', f.markers[-1][1])
        self.assertFalse(f.los_reads)

    def test_post_move_weapon_range_ammo_and_native_disabled_state(self):
        """Confirm the projected firing lane against native ammo, range and availability."""
        for mode, code, ammo, maximum, expected in (
            ('empty', 'AA_NoTargets', False, 20, 'post_move_ammo'),
            ('disabled', 'AA_UnitIsSuppressed', True, 20, 'no_legal_role'),
            ('out_of_range', 'AA_Success', True, 9, 'no_safe_lane'),
            ('in_range', 'AA_NoTargets', True, 20, 'selection=correction'),
        ):
            with self.subTest(mode=mode):
                f = AmbushFixture()
                shot, _ = f.ability(f.rear, 'StandardShot', code=code, ammo=ammo)
                shot.GetValidWeaponRange = lambda *_: (0, maximum)
                unit, *_, details = f.select()
                self.assertIs(unit, f.rear if mode == 'in_range' else f.opener)
                self.assertIn(expected, details)

    def test_patrol_reaction_cap_keeps_opening_but_allows_a_direct_shot_correction(self):
        """Preserve the current reaction ceiling and keep the direct-shot move available."""
        for already_armed, use_direct in [(True, False), (False, False), (True, True)]:
            with self.subTest(already_armed=already_armed, use_direct=use_direct):
                f = AmbushFixture()
                f.reaction_limit = 1
                if already_armed:
                    f.ally.ap = 0
                    f.ally.reserve = ['ow']
                    f.ability(f.ally, 'OverwatchShot', code='AA_Unavailable')
                else:
                    f.reactions_ordered = 1
                if use_direct:
                    f.ability(f.rear, 'StandardShot', code='AA_NoTargets')
                else:
                    arm, _ = f.ability(f.rear, 'Overwatch', [2])
                    arm.reaction, _ = f.ability(f.rear, 'OverwatchShot', code='AA_Unavailable')
                unit, *_, details = f.select()
                self.assertIs(unit, f.rear if use_direct else f.opener)
                if already_armed and not use_direct:
                    self.assertIn('patrol_reaction_limit', details)

    def test_projected_target_requires_supported_native_conditions(self):
        """Exclude unrecognized conditions and conditions the selected hostile fails."""
        f = AmbushFixture()
        shot, _ = f.ability(f.rear, 'StandardShot', code='AA_NoTargets')
        condition = Record(Class='X2Condition_UnitProperty', MeetsCondition=lambda *_: 'AA_Success',
                           MeetsConditionWithSource=lambda *_: 'AA_Success',
                           AbilityMeetsCondition=lambda *_: 'AA_UnitIsImmune')
        shot.GetMyTemplate().AbilityTargetConditions.AddItem(condition)
        self.assertFalse(f.squad.AmbushMoveTargetAllowed(shot, f.rear, f.enemy))
        self.assertIs(f.select()[1], f.opening)
        condition.AbilityMeetsCondition = lambda *_: 'AA_Success'
        self.assertTrue(f.squad.AmbushMoveTargetAllowed(shot, f.rear, f.enemy))
        self.assertIs(f.select()[0], f.rear)
        condition.Class = 'UnsupportedModCondition'
        self.assertIs(f.select()[1], f.opening)

    def test_existing_delayed_field_preserves_an_opening_over_stationary_arming(self):
        """Use current detonation risk for the opener and for the proposed overwatcher."""
        for endangered_unit in (1, 2):
            with self.subTest(endangered_unit=endangered_unit):
                f = AmbushFixture()
                f.delayed_hazard = endangered_unit
                arm, _ = f.ability(f.rear, 'Overwatch', [2])
                arm.reaction, _ = f.ability(f.rear, 'OverwatchShot', code='AA_Unavailable')
                self.assertIs(f.select()[1], f.opening)
                self.assertIn('outcome=pressure' if endangered_unit == 1 else 'selection=opening', f.markers[-1][1])

    def test_retained_concealment_blocks_all_three_opening_reaction_paths(self):
        """Compare a retaining effect with ordinary squad concealment for the same native actions."""
        for path in ('reserve', 'arm_now', 'arm_after_move'):
            for retains in (False, True):
                with self.subTest(path=path, retains=retains):
                    f = AmbushFixture()
                    effect = f.concealment_effect(f.rear, retains=retains)
                    reaction, _ = f.ability(f.rear, 'OverwatchShot', code='AA_Unavailable')
                    if path == 'reserve':
                        f.rear.ap = 0
                        f.rear.reserve = ['ow']
                        expected = 'unit=2:reaction_reserved'
                    else:
                        arm, _ = f.ability(f.rear, 'Overwatch', [2])
                        arm.reaction = reaction
                        reaction.current_lane = path == 'arm_now'
                        expected = 'arm:2' if reaction.current_lane else 'move_role=move:OverwatchShot'
                    unit, _, _, _, _, details = f.select()
                    if retains:
                        self.assertIs(unit, f.opener)
                        self.assertIn('ready=1', details)
                        self.assertIn('reaction=2:concealment_retained', details)
                        self.assertNotIn(expected, details)
                        self.assertEqual(f.los_reads, [])
                    else:
                        self.assertIs(unit, f.opener if path == 'reserve' else f.rear)
                        self.assertIn(expected, details)
                    effect.GetX2Effect().RetainIndividualConcealment.assert_called_once_with(effect, f.rear)

    def test_retained_concealment_preserves_ready_direct_roles(self):
        """Count a native shot or legal support even if the soldier cannot react on reveal."""
        for ability, recipient, role in [('StandardShot', 90, 'shot'), ('AidProtocol', 1, 'support')]:
            with self.subTest(role=role):
                f = AmbushFixture()
                f.concealment_effect(f.rear, retains=True)
                f.rear.reserve = ['ow']
                f.rear.ap = 0
                f.ability(f.rear, 'OverwatchShot', code='AA_Unavailable')
                f.ability(f.rear, ability, [recipient], ap=0)
                _, action, _, _, _, details = f.select()
                self.assertIs(action, f.opening)
                self.assertIn('ready=2', details)
                self.assertIn(f'unit=2:{role}:{ability}', details)
                self.assertIn('reaction=2:concealment_retained', details)

    def test_retained_concealment_allows_move_for_a_legal_direct_shot(self):
        """Keep the direct-shot projection when excluding the same soldier's reaction options."""
        f = AmbushFixture()
        f.concealment_effect(f.rear, retains=True)
        arm, _ = f.ability(f.rear, 'Overwatch', [2])
        arm.reaction, _ = f.ability(f.rear, 'OverwatchShot', code='AA_Unavailable')
        f.ability(f.rear, 'StandardShot', code='AA_NoTargets')
        unit, _, _, path, _, details = f.select()
        self.assertIs(unit, f.rear)
        self.assertGreater(path.Length, 1)
        self.assertIn('move_role=move:StandardShot', details)
        self.assertIn('reaction=2:concealment_retained', details)

    def test_missing_concealment_evidence_preserves_the_native_opening(self):
        """An unreadable effect keeps the opener even when a different soldier could prepare."""
        for missing in ('state', 'template'):
            with self.subTest(missing=missing):
                f = AmbushFixture()
                f.concealment_effect(f.rear, missing=missing)
                f.ability(f.rear, 'AidProtocol', [1])
                f.ability(f.ally, 'StandardShot', code='AA_NoTargets')
                unit, action, _, path, preparations, details = f.select()
                self.assertIs(unit, f.opener)
                self.assertIs(action, f.opening)
                self.assertEqual((path, preparations, f.los_reads), ([], 0, []))
                self.assertIn('ready=2 unknown=1', details)
                self.assertIn('outcome=incomplete selection=opening', details)
                self.assertIn('reaction=2:concealment_unknown', details)

    def test_reaction_concealment_read_uses_active_and_relevant_effects_only(self):
        """A positive effect settles the result despite a missing ref, while inactive effects confer nothing."""
        f = AmbushFixture()
        read = f.squad.ReadAmbushReactionConcealment
        self.assertEqual(read(f.rear), 'revealed')
        removed = f.concealment_effect(f.rear, retains=True)
        removed.bRemoved = True
        self.assertEqual(read(f.rear), 'revealed')
        removed.GetX2Effect().RetainIndividualConcealment.assert_not_called()
        f.concealment_effect(f.rear, missing='state')
        self.assertEqual(read(f.rear), 'unknown')
        retaining = f.concealment_effect(f.rear, retains=True)
        self.assertEqual(read(f.rear), 'retained')
        f.rear.individually_concealed = False
        self.assertEqual(read(f.rear), 'revealed')
        retaining.GetX2Effect().RetainIndividualConcealment.assert_called_once_with(retaining, f.rear)
