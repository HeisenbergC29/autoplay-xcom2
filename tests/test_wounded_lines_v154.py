"""#538. Native-offer doubles through typed AP, actual wounded forecasts and decision evidence."""
from copy import copy
import re
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_move_receipt_v101 as moves
import test_pull_geometry_v148 as geo
import test_reload_reserve_v58 as reload
import test_wounded_move_comparison as wounded
from test_live_unit_stats import UCArray
from test_mission_log import LOG, record
from test_routine_contact_budget_v55 import RouteCandidateArray, compile_fragment
from test_ui_gating import CLASSES, function_body

SOURCE = (CLASSES / 'APX_WoundedShots.uc').read_text()
FIELDS = 'Snapshot,Shooter,Pairs,HistoryIndex,Selected,Blocked,Filtered,Invalid,Projected,bStale,bPartial,bLimited'
ref = geo.orders.ref


def new_lines(scene):
    """Run the actual per-route inventory and map ownership guards in one UC namespace."""
    state = NS(**dict.fromkeys(FIELDS.split(','), 0))
    env = vars(state)
    env.update(Pairs=UCArray(), MakePair=lambda: NS(bRead=False), TACTICALRULES=scene.rules, INDEX_NONE=-1,
               Geometry=geo.geometry(scene.world, scene.history, scene.rules))
    for name, params in re.findall(r'\bfunction\s+(?:\w+\s+)?(\w+)\s*\(([^)]*)\)\s*\{', SOURCE, re.S):
        body = function_body(SOURCE, name).replace("class'APX_PullGeometry'.static.", 'Geometry.')
        body = body.replace('local ShotPair Pair;', 'Pair=MakePair();')
        body = re.sub(r"class'(\w+)'\.(?:static|default|const)\.", r"\1.", body)
        body = body.replace('++Unknown;', 'Unknown += 1;').replace('++Excluded;', 'Excluded += 1;')
        if name == 'PriceSupport':
            body = 'Unknown=0; Excluded=0; Possible=0; Escape=0; bControl=false;' + body
        body = body.replace('for (Index = 0; Index < Pairs.Length; ++Index)', 'for Index in range(Pairs.Length)')
        args = ','.join(v.split()[-1] for v in params.split(',') if v.strip())
        fn = compile_fragment(name, args, 'global ' + FIELDS + ';' + body, env)
        env[name] = FunctionType(fn.__code__, env)
    return state


def bind_offers(fx):
    """Translate stock array copies, native out parameters and the two real AP readers."""
    env = fx.own_stat
    check, project = reload.bind_movement_points(env)

    def spend(soldier, points):
        """Pass the copied typed points to both offer scans without changing the actor."""
        ok, left = project(soldier, RouteCandidateArray())
        points[:] = left
        return ok

    env.update(CanAttackWithActionPoints=check, ActionPointsAfterBlueMove=spend)
    env['Mission'].CanAttackWithActionPoints = check
    env['Mission'].ActionPointsAfterBlueMove = spend
    output = 'return (BestNow, BestAfterMove);'
    body = function_body(wounded.MISSION.read_text(), 'GetMoveAttackOptions')
    body = re.sub(r"class'APX_CombatPlanner'\.(default|static)\.", 'Combat.', body)
    body = body.replace('local GameRulesCache_Unit Cache;', 'Cache = Struct();')
    body = body.replace('return;', output) + output
    return compile_fragment('Options', 'UnitState,VisibleEnemies,Lines', body, env)


def bind_forecasts(fx):
    """Run the full forecast collector with native cover, cost and shot breakdown doubles."""
    fx.bind(wounded.REPOSITION, 'SupportsForecast', 'Ability,bStationary=False', (
        ("class'X2AbilityToHitCalc_StandardAim'", "'standard'"),))
    fx.bind(wounded.REPOSITION, 'EndsTurnForForecast', 'Ability,UnitState', (
        ('foreach Ability.GetMyTemplate().AbilityCosts(Cost)', 'for Cost in Ability.GetMyTemplate().AbilityCosts'),))
    fx.bind(wounded.REPOSITION, 'HasVisibleRuler', 'VisibleEnemies')
    fx.bind(wounded.REPOSITION, 'CanForecastUnit', 'UnitState', (
        ("class'APX_HazardKnowledge'.static.", 'Hazard.'),))
    source = function_body(wounded.REPOSITION.read_text(), 'GatherForecasts')
    source = re.sub(r"class'APX_CombatPlanner'\.(static|default)\.", 'Combat.', source)
    source = source.replace("class'APX_MissionPlanner'.static.", 'Mission.')
    source = source.replace("class'XLocalizedData'.default.", "Labels.")
    source = source.replace('local GameRulesCache_Unit Cache;', 'Cache=Struct(); Visibility=Struct(); Breakdown=Struct();')
    source = source.replace('local AttackForecast Forecast;', 'Forecast=Struct();')
    source = source.replace('Forecasts.AddItem(Forecast);', 'Forecasts.AddItem(Copy(Forecast));')
    source = re.sub(r'for \((\w+) = 0; \1 < (.*?); \+\+\1\)', r'for \1 in range(\2)', source)
    gather = compile_fragment('GatherForecasts',
        'UnitState,VisibleEnemies,Forecasts,OpeningShot,bWoundedComparison,Lines', source, fx.own_stat)
    fx.compare_with_lines.__globals__['GatherForecasts'] = gather


class Route:
    """One local grenadier, a standard weapon, two native targets and independent incoming LOS."""

    def __init__(self):
        """Reuse the wounded scoring and typed point fixtures without rediscovering their tests."""
        self.fx = f = wounded.WoundedMoveTests()
        f.setUp()
        self.world, self.history = f.world, f.history
        self.world.NumRebuilds = 0
        self.frame, self.player = object(), 1
        self.history.GetGameStateFromHistory = lambda _: self.frame
        self.history.GetCurrentHistoryIndex.return_value = 10
        self.unit = u = f.shooter
        self.unit.ActionPoints = RouteCandidateArray(['standard', 'standard'])
        u.NumActionPoints = lambda: len(u.ActionPoints)
        u.GetAssociatedPlayerID = lambda: 1
        u.GetTeam = lambda: 'XCOM'
        u.GetReference = lambda: ref(11)
        u.IsAlive = u.IsAbleToAct = lambda: True
        u.bRemoved = u.bRemovedFromPlay = False
        u.IsConcealed = lambda: False
        u.FindAbility = lambda name: ref(30 if name == 'StandardMove' else 0)
        u.HasHeightAdvantageOver = lambda *_: False
        u.TileDistanceBetween = lambda target: abs(target.TileLocation.X - u.TileLocation.X)
        u.GetVisualizer = lambda: u
        self.path = UCArray([f.start, f.end])
        self.rules = rules = f.own_stat['TACTICALRULES']
        rules.GetLocalClientPlayerObjectID = lambda: self.player
        rules.GetCachedUnitActionPlayerRef = lambda: ref(self.player)
        rules.GetGameRulesCache_Unit = Mock(side_effect=self.cache)
        f.visibility.GetVisibilityInfo = self.current
        f.visibility.GetVisibilityInfoFromRemoteLocation = Mock(side_effect=self.remote)
        f.visibility.EvaluateConditions.side_effect = lambda info, *_: self.gates[info.TargetID] != 'filter'
        self.gates = {21: 'blocked', 22: 'blocked'}
        self.values = {21: 45.82, 22: 24.0}
        self.stamp = 10
        f.enemy.CanTakeCover = lambda: True
        f.enemy.FindAbility = lambda _: ref(0)
        f.enemies[22] = NS(**vars(f.enemy))
        f.enemies[22].ObjectID = 22
        f.refs.AddItem(ref(22))
        f.enemies[11] = u
        cost = reload.ReloadReserveTests.cost
        f.enemies[30] = NS(GetMyTemplate=lambda: NS(AbilityCosts=UCArray([cost(types=('standard',))])))
        self.actions = UCArray()
        self.shot = self.add(31, 41, (21, 22))
        env = f.own_stat
        env.update(Min=min, INDEX_NONE=-1, Copy=copy, MakePoints=RouteCandidateArray,
                   XComGameState_Ability=lambda item: item, X2AbilityCost_ActionPoints=lambda item: item,
                   X2WeaponTemplate=lambda item: item, Hazard=NS(HasBlockingHazard=lambda *_:False))
        env['Mission'].HasLegalMove = lambda _: True
        env['Mission'].ShouldEvacuate = lambda _: False
        combat = env['Combat']
        combat.AttackAbilities = UCArray(['StandardShot', 'PistolStandardShot', 'OtherShot'])
        combat.MinimumHitChance = 10
        combat.IsVisibleHostile = lambda _, target, refs: target is not None and target.ObjectID in self.gates
        combat.AdditionalTargetsAreSafe = lambda *_: True
        combat.ScoreAttack = Mock(side_effect=lambda _, row, target: self.values[target.ObjectID])
        self.options = bind_offers(f)
        bind_forecasts(f)

    def add(self, number, item_id, targets, name='StandardShot'):
        """Install an owned, consumptive action with a separate weapon and native target order."""
        f = self.fx
        weapon = NS(ObjectID=item_id, OwnerStateObject=ref(11), Ammo=2, GetMyTemplate=lambda: f.weapon,
                    GetMyWeaponUpgradeTemplateNames=lambda: UCArray())
        style = NS(IsA=lambda _:False, ValidatePrimaryTargetOptionFromRemoteLocation=lambda u, tile, target:
                   self.gates[target.ObjectID] != 'invalid')
        aim = NS(Class='standard', IsA=lambda _: False, bMeleeAttack=False, bIndirectFire=False,
                 bReactionFire=False, bGuaranteedHit=False, FinalMultiplier=1, bIgnoreCoverBonus=False)
        template = NS(AbilityToHitCalc=aim, AbilityTargetStyle=style, AbilityMultiTargetStyle=None,
                      TargetingMethod=None, AbilityTargetEffects=UCArray(),
                      AbilityCosts=UCArray([reload.ReloadReserveTests.cost(consume_all=True)]))
        ability = NS(ObjectID=number, OwnerStateObject=ref(11), bRemoved=False, GetMyTemplate=lambda:template,
                     GetMyTemplateName=lambda:name, GetSourceWeapon=lambda: weapon, GetShotBreakdown=self.breakdown)
        f.enemies[number], f.enemies[item_id] = ability, weapon
        self.actions.append(geo.orders.offer(number, *targets))
        return ability

    @staticmethod
    def breakdown(target, result):
        """Return a live standing preview. The destination never has a native roll."""
        result.Modifiers, result.SpecialGuaranteedHit = UCArray(), ''
        return 52 if target.PrimaryTarget.ObjectID == 21 else 48

    def cache(self, owner, cache):
        """Supply the actual same-frame offer for both existing passes."""
        cache.UnitObjectRef, cache.LastUpdateHistoryIndex = owner, self.stamp
        cache.AvailableActions = self.actions
        return True

    @staticmethod
    def current(source, target, info):
        """Both targets start visible to the soldier."""
        info.bVisibleGameplay = True
        return True

    def remote(self, source, tile, target, info):
        """Distinguish outgoing previews from enemy geometry and absent relationships."""
        if source != 11:
            return self.fx.read_remote(source, tile, target, info)
        if tile != self.fx.end:
            raise AssertionError('not the proposed endpoint')
        gate = self.gates[target]
        if gate == 'missing':
            return False
        if gate == 'reversed':
            info.SourceID, info.TargetID = target, source
        info.bClearLOS = gate != 'blocked'
        info.TargetCover = 'open'
        return True

    def compare(self, base=62, before=125.3495, after=14.6241):
        """Pass the actual AP scan to the actual exposure, forecast and scoring functions."""
        self.view = new_lines(self)
        now, ap = self.options(self.unit, self.fx.refs, self.view)
        return self.fx.compare_with_lines(self.unit, self.fx.end, self.fx.refs, base, before, after,
                                          now, ap, self.view, '')


def analyze(details, choice='', revision=154, history=10):
    """Use production log parsing with one or more candidates before an optional native receipt."""
    rows = [record(1, 'start', f'revision=mission-report-v{revision}'),
            record(2, 'decision', f'turn=4|history={history}')]
    for detail in details:
        rows.append(record(len(rows) + 1, 'marker', 'kind=wounded_move_comparison|details=' + detail))
    if choice:
        rows.append(record(len(rows) + 1, 'chosen', choice))
    data = LOG.analyze_logs([('Launch.log', '\n'.join(rows))])
    decision, = data['sessions'][0]['decision_evidence']['decisions']
    return decision, LOG.human_summary(data)


def outcome(detail):
    """Require one coherent, unambiguous shot comparison."""
    shot, = analyze([detail])[0]['wounded_shots']
    return shot


class WoundedShotTests(unittest.TestCase):
    """Verify policy decisions on the same native AP budget and independently mutable geometry."""

    def test_outgoing_pairs(self):
        """Two affirmative exclusions cost the whole opportunity, a missing relationship does not."""
        r = Route()
        for gate, expected in (('blocked', 'excluded'), ('filter', 'excluded'), ('invalid', 'excluded'),
                               ('missing', 'unknown'), ('reversed', 'unknown')):
            with self.subTest(gate=gate):
                r.gates[22] = gate
                score, detail = r.compare()
                result = outcome(detail)
                self.assertEqual(expected, result['basis'])
                self.assertEqual(45.82, result['after_ap'])
                self.assertEqual(2 if gate == 'blocked' else 1, result['blocked'])
                self.assertEqual(int(gate == 'filter'), result['filtered'])
                self.assertEqual(int(gate == 'invalid'), result['invalid'])
                if expected == 'excluded':
                    self.assertEqual((3, 0, 'complete'), (score, result['credit'], result['coverage']))
                else:
                    self.assertIsNone(result['geometry'])
                    self.assertAlmostEqual(45.82 * .65, result['credit'])
                    self.assertAlmostEqual(62 - 16 - 45.82 * .35, score)

    def test_surviving_pair_in_both_orders(self):
        """A lower valued second target supplies its own AP and range data, even with partial coverage."""
        r = Route()
        r.gates[22] = 'open'
        for slot, gate in ((1, 'blocked'), (0, 'missing')):
            r.gates[21] = gate
            score, detail = r.compare()
            entry = outcome(detail)
            pair = entry['pair']
            self.assertEqual((31, 41, 22, slot, 24, 48, 34), tuple(pair[k] for k in (
                'ability_id', 'weapon', 'target', 'index', 'ap_value', 'native_chance', 'projected_chance')))
            self.assertAlmostEqual(5 + (24 - 5) * 34 / 48, entry['geometry'])
            self.assertEqual('complete' if slot else 'partial', entry['coverage'])
            self.assertAlmostEqual(18.63833333, score)
            self.assertEqual(45.82, entry['after_ap'])
            r.actions[0].AvailableTargets.reverse()

    def test_distinct_weapon_and_unsupported_or_replaced_offers(self):
        """An unmodeled, lost or swapped offer prevents a global negative verdict."""
        r = Route()
        r.actions[0].AvailableTargets.append(geo.orders.offer(31, 999).AvailableTargets[0])
        self.assertEqual('unknown', outcome(r.compare()[1])['basis'])
        r.actions[0].AvailableTargets.pop()
        gun = r.add(32, 42, (22,), 'OtherShot')
        self.assertEqual('unknown', outcome(r.compare()[1])['basis'])
        gun.GetMyTemplateName = lambda:'PistolStandardShot'
        self.assertEqual('excluded', outcome(r.compare()[1])['basis'])
        r.gates[22] = 'open'
        r.actions[0].AvailableTargets.pop()
        self.assertEqual(42, outcome(r.compare()[1])['pair']['weapon'])
        gun.GetSourceWeapon = Mock(side_effect=[r.fx.enemies[42], r.fx.enemies[41]])
        result = outcome(r.compare()[1])
        self.assertEqual(('partial', 'unknown'), (result['coverage'], result['basis']))
        gun.GetSourceWeapon = lambda: None
        self.assertEqual('unknown', outcome(r.compare()[1])['basis'])

    def test_typed_points_and_forecast_limits(self):
        """Wrong point types cannot pay for a shot, and bounded collections cannot prove a loss."""
        r = Route()
        r.unit.ActionPoints[:] = ['move', 'standard']
        entry = outcome(r.compare()[1])
        self.assertEqual(('no_current_shot_retained_by_ap', 0, 0),
                         (entry['basis'], entry['after_ap'], entry['credit']))
        self.assertEqual(['move', 'standard'], r.unit.ActionPoints)
        r.unit.ActionPoints[:] = ['standard'] * 2
        for n in (9, 8):
            r.actions[0] = geo.orders.offer(31, *([21, 22] * 5)[:n])
            if n == 8:
                r.add(32, 42, (21, 22) * 4, 'PistolStandardShot')
            result = outcome(r.compare()[1])
            self.assertEqual(('limited', 'unknown'), (result['coverage'], result['basis']))
            self.assertEqual(8 if n == 9 else 16, result['blocked'])
        r.actions[:] = [geo.orders.offer(31, 21)] + [geo.orders.offer(999) for _ in range(64)]
        self.assertEqual('limited', outcome(r.compare()[1])['coverage'])

    def test_changed_player_frame_or_geometry(self):
        """Stale evidence cannot price the move, even after a successful preview."""
        for cause in ('cache', 'world', 'player', 'frame', 'history'):
            with self.subTest(cause=cause):
                r = Route()
                if cause == 'cache':
                    r.stamp = 9

                def changed(source, tile, target, info):
                    """Change exactly one decision dependency while observing the shooter's line."""
                    if source == 11:
                        if cause == 'world':
                            r.world.NumRebuilds += 1
                        if cause == 'player':
                            r.player = 2
                        if cause == 'frame':
                            r.frame = object()
                        if cause == 'history':
                            r.history.GetCurrentHistoryIndex.return_value = 11
                    return r.remote(source, tile, target, info)

                r.fx.visibility.GetVisibilityInfoFromRemoteLocation.side_effect = changed
                self.assertEqual((62, 'wounded_compare=stale'), r.compare())
                self.assertNotIn('wounded_shots', analyze(['wounded_compare=stale'])[0])

    def test_d42_withdrawal_dispatch_and_fresh_offer(self):
        """Run route ranking, actual move dispatch and the next committed cache with or without a marker."""
        results = []
        for enabled in (False, True):
            r = Route()
            r.world.CanSeeTileToTile.side_effect = lambda _, tile, __: tile != r.fx.end
            view = new_lines(r)
            rank = r.fx.bind_route_score(options=r.options, create=lambda: view)
            score, detail = rank(r.unit, r.path, r.fx.refs, 125.3495, 14.6241)
            # This fixture has a 45.82 shot. The escape still wins if the
            # competing native action has the reported D42 value.
            self.assertAlmostEqual(62 + (125.3495 - 14.6241 - 40) / 10 - 45.82 * .04, score)
            self.assertGreater(score, 64.6367)
            previews = r.fx.visibility.GetVisibilityInfoFromRemoteLocation
            self.assertEqual(2, sum(c.args[0] == 11 for c in previews.call_args_list))
            receipt = moves.MovementReceiptTests()
            receipt.setUp()
            receipt.uc['Emit']('start', '|history=10|mission=Test|revision=mission-report-v154')
            receipt.uc['BeginDecision']()
            make = function_body(wounded.CONTROLLER.read_text(), 'MakeDecision')
            start = make.index('if (MissionRecorder != none && InStr(MissionMoveDiagnostic, " wounded_compare=")')
            gate = make[start:make.index(';', start)+1]
            marker = NS(Marker=lambda kind, text:receipt.uc['Emit']('marker', '|kind=' + kind + '|details=' + text))
            compile_fragment('RecordWounded', 'MissionRecorder,MissionMoveDiagnostic', gate,
                             dict(InStr=str.find, INDEX_NONE=-1))(marker if enabled else None, detail)

            def commit(actor, path):
                """Publish one native move result with AP left and no currently legal gun target."""
                actor.TileLocation = path[-1]
                actor.ActionPoints.pop()
                r.history.GetCurrentHistoryIndex.return_value = r.stamp = 11
                r.actions[0] = geo.orders.offer(31)
                r.actions[0].AvailableCode = 'AA_NoTargets'
                return True

            submit = Mock(side_effect=commit)
            pathing = NS(ClearAllWaypoints=Mock())
            dispatch = moves.controller_move(receipt.uc, submit, pathing, Mock(), recording=enabled)
            dispatch(r.unit, r.path, score, 'mission', '')
            submit.assert_called_once_with(r.unit, r.path)
            self.assertEqual(int(enabled), len(receipt.moves()))
            self.assertEqual((0, 0), r.options(r.unit, r.fx.refs, new_lines(r)))
            self.assertFalse(view.Current(r.unit, 10))
            results.append((score, r.unit.ObjectID, r.unit.NumActionPoints(), previews.call_count))
            if enabled:
                self.assertTrue(receipt.moves()[0]['accepted'])
                data = LOG.analyze_logs([('Launch.log', '\n'.join(receipt.fixture.logs))])
                row, = data['sessions'][0]['decision_evidence']['decisions']
                entry, = row['wounded_shots']
                self.assertTrue(entry['matches_choice'])
                self.assertEqual(('excluded', None, score), (entry['basis'], entry['credit'], entry['score_after']))
                self.assertAlmostEqual(score - 62, entry['escape_premium'])
                self.assertIn('credit=waived', LOG.human_summary(data))
                self.assertNotEqual('matched_result', row['status'])
        self.assertEqual(*results)

    def test_damaged_and_competing_comparisons(self):
        """Bind pre-order forecasts by actor and exact coordinates and discard corrupted evidence."""
        r = Route()
        r.gates[22] = 'open'
        _, detail = r.compare()
        choice = 'kind=move|move_planner=mission|unit=11|x=9|y=2|z=1|history_before=10|accepted=False'
        row, summary = analyze([detail, detail.replace('unit=11', 'unit=12')], choice)
        self.assertEqual([11, 12], [shot['unit'] for shot in row['wounded_shots']])
        self.assertFalse(any(shot['matches_choice'] for shot in row['wounded_shots']))
        self.assertIn('weapon=41 target=22', summary)
        self.assertEqual('rejected', row['status'])
        self.assertNotIn('wounded_shots', analyze([detail], revision=153)[0])
        self.assertNotIn('wounded_shots', analyze([detail], history=11)[0])
        self.assertNotIn('wounded_shots', analyze([detail, detail])[0])
        for old, new in (('shot_blocked=1', 'shot_blocked=2'), ('paired_ap=24', 'paired_ap=99'),
                         ('paired_target=22', 'paired_target=11'), ('paired_weapon=41', 'paired_weapon=0'),
                         ('shot_pairs=2', 'shot_pairs=2 shot_pairs=2'), ('shot_credit=', 'shot_credit=9'),
                         ('score_after=', 'score_after=9'), ('shot_history=10', 'shot_history=11'),
                         ('wounded_compare=nominal_geometry', 'wounded_compare=excluded')):
            self.assertIn(old, detail)
            self.assertNotIn('wounded_shots', analyze([detail.replace(old, new)])[0])
