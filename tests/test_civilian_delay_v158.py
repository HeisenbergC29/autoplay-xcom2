"""One zero-margin decision with stock-shaped units, actions, typed AP and native map doubles."""
from copy import copy
import re
from types import FunctionType, SimpleNamespace as NS
import unittest

import test_civilian_rescue_choice as rescue
import test_bind_reload_v97 as costs
import test_routine_overwatch_evidence as recording
from test_bind_release_attack import ref
from test_live_unit_stats import UCArray
from test_mission_log import LOG, record
from test_routine_contact_budget_v55 import compile_fragment, RouteCandidateArray
from test_ui_gating import CLASSES, function_body

SOURCE = (CLASSES / 'APX_CivilianDelay.uc').read_text()
MAIN = function_body(rescue.combat.CONTROLLER.read_text(), 'MakeDecision')


def intervention():
    """Initialize the native defaults for an empty comparison."""
    return NS(ActorID=0, CivilianID=0, SourceID=0, Count=0, AbilityID=0, AP=0, WaitID=0,
              Chance=0., Credit=0., Value=0., Kind='')


def translate(med):
    """Run all real methods with the existing medical fixture's LOS, damage and AP methods."""
    delay = NS(**med.env)
    env, fields = vars(delay), []
    for kind, names in re.findall(r'^var (?:private|privatewrite) (\S+) ([^;]+);', SOURCE, re.M):
        for name in names.split(', '):
            fields.append(name)
            env[name] = UCArray() if kind.startswith('array') else intervention() if kind == 'Intervention' else 0
    env.update(APX_MissionPlanner=delay.Mission, APX_ActionEconomy=delay.Economy, UCArray=UCArray,
               APX_CivilianRescueKnowledge=delay.Rescue, APX_SquadPlanner=NS(IsLocalSoldier=lambda u,p:u.owner==p),
               MakeIntervention=intervention, copy=copy)
    delay.Mission.GetMeleeThreatReach = lambda enemy:enemy.melee
    delay.APX_CombatPlanner = NS(ReadReloadPointCost=lambda u,a,w: w.cost)
    delay.Mission.GetVisibleThreats = lambda _, refs:refs.extend(med.visible)
    delay.Rescue.CivilianAttackScore = med.attack.env['Civilian'].CivilianAttackScore
    valid = costs.adapt(function_body(costs.SOURCE, 'ValidCost')).replace('local array<name> Seen;', 'Seen=UCArray();')
    delay.APX_BindReload = NS(ValidCost=compile_fragment('ValidCost', 'Cost,bMovement', valid, env))
    for name, params in re.findall(r'\bfunction\s+(?:\w+\s+)?(\w+)\(([^)]*)\)\s*\{', SOURCE, re.S):
        args = ','.join(v.split()[-1] for v in params.split(',') if v.strip())
        body = costs.adapt(function_body(SOURCE, name))
        body = body.replace('local KnownWeapon Profile;', 'Profile=NS(Strike=0);')
        body = body.replace('local GameRulesCache_VisibilityInfo Sight;', 'Sight=NS();')
        body = body.replace('if (APX_MissionPlanner.GetMeleeThreatReach(Enemy, StrikeAbility, Radius) < 0.0',
                            'Reach,StrikeAbility,Radius=APX_MissionPlanner.GetMeleeThreatReach(Enemy); if (Reach < 0.0')
        body = body.replace('Ability.GetSourceWeapon(), Total, Standard)', 'Ability.GetSourceWeapon())')
        body = body.replace('local Exposure Row;', 'Row=NS(Sources=UCArray());')
        body = body.replace('local DelayOffer Row;', 'Row=NS(bUnknownCost=False);')
        body = body.replace('local Intervention Candidate;', 'Candidate=MakeIntervention();')
        body = body.replace('local array<StateObjectReference> Enemies;', 'Enemies=UCArray();')
        body = body.replace('local int CivilianID, SourceID, Count;', 'CivilianID=0; SourceID=0; Count=0;')
        body = body.replace('local int Count;', 'Count=0;')
        body = body.replace('foreach Follow.GetMyTemplate().AbilityCosts(Cost)', 'for Cost in Follow.GetMyTemplate().AbilityCosts')
        body = body.replace('|| !APX_ActionEconomy.ProjectAfterAction(Waiting.Ability, Waiting.Soldier, Points))',
                            ') return -1; ok,Points=APX_ActionEconomy.ProjectAfterAction(Waiting.Ability, Waiting.Soldier, UCArray()); if (!ok)')
        body = re.sub(r'(BestShot|BestRoute|Shot) = (Candidate|Shot);', r'\1 = copy(\2);', body)
        code = compile_fragment(name, args, 'global '+','.join(fields)+';'+body, env)
        env[name] = FunctionType(code.__code__, env)
    return delay


class CivilianDelayTests(unittest.TestCase):
    """Share one frame between the controller, native combat scan, route and deferral decisions."""

    def setUp(self):
        """One real rescue offer, a primary weapon, a competing self action and a legal shot."""
        m = self.med = rescue.CivilianMedicalChoiceTests()
        m.setUp()
        self.c, self.s, self.fx = m.base, m.soldier, m.attack
        self.s.owner = 1
        self.c.squad_units = [self.s]
        self.c.squad_calls = []
        m.world.IsTileOutOfRange = lambda _:False
        self.weapon = NS(bRemoved=False, OwnerStateObject=ref(10), Ammo=1, GetClipSize=lambda:4,
                         GetMyTemplate=lambda:m.weapon)
        m.hostile.GetPrimaryWeapon = lambda:self.weapon
        m.move.bRemoved = False
        m.move_cost.bConsumeAllPoints = False
        self.delay_cost = costs.COST(types=('standard',), bConsumeAllPoints=False)
        self.item = NS(cost=1)
        self.wait = NS(ObjectID=103, GetSourceWeapon=lambda:self.item, OwnerStateObject=ref(1), bRemoved=False, GetMyTemplateName=lambda:'Reload',
                       GetMyTemplate=lambda:NS(AbilityCosts=UCArray([self.delay_cost]), AbilityMultiTargetStyle=None))
        self.offer = copy(m.heal_action)
        self.offer.AbilityObjectRef = ref(103)
        m.abilities[103] = self.wait
        self.driver = NS(CanUseMove=self.c.can_move, CanUseAction=m.use_action,
                         HasAmbushStationaryHazard=lambda _:m.stationary_hazard,
                         CurrentFireDecision=self.c.bind_offers(None,m.use_action)['CurrentFireDecision'])
        self.select(self.s)
        self.markers = UCArray([ref(20)])
        self.d = self.c.delay = translate(m)

    def select(self, actor):
        """Attach only the acting soldier to the current native object lookup."""
        lookup = self.med.history.GetGameStateForObjectID
        self.med.history.GetGameStateForObjectID = lambda oid,*args: actor if oid == actor.ObjectID else lookup(oid,*args)

    def begin(self, urgent=False, actor=None, last=0):
        """Use the native risk reader once per frame without simulating an enemy turn."""
        self.d.Begin(self.driver, self.med.history.index, 1, actor or self.s, self.markers, urgent, last)
        return self.d.Gate

    def note(self, score=35., reload=True):
        """Expose a legal self action after its ordinary score has been determined."""
        self.d.NoteWait(self.s, self.wait, self.offer, 0, score, reload)

    def test_direct_or_obstructed_at_same_range(self):
        """Geometry rather than range alone supplies the single 30-point premium."""
        for blocked, ammo, shield, expected in ((False, 1, 0, 68), (True, 1, 0, 44),
                                              (False, 0, 0, 44), (False, 1, 6, 44)):
            with self.subTest(blocked=blocked, ammo=ammo, shield=shield):
                self.setUp()
                if blocked:
                    self.med.occluded.append(self.c.first.TileLocation)
                self.weapon.Ammo = ammo
                self.c.first.GetCurrentStat = lambda stat:1 if stat == 'HP' else shield
                self.assertEqual('direct' if expected > 44 else 'no_direct', self.begin())
                self.assertEqual(expected, self.d.PriceAttack(self.s, self.wait, 10, 44, .8, True))
                self.assertEqual(44, self.d.PriceAttack(self.s, self.wait, 11, 44, .8, True))
                self.assertEqual(44, self.d.PriceAttack(self.s, self.wait, 10, 44, 0., True))

    def test_shared_risk_and_multiple_markers(self):
        """No duplicate actor, marker or proximity bonuses, even past eight tiles."""
        enemy = copy(self.med.hostile)
        enemy.ObjectID = 11
        weapon = copy(self.weapon)
        weapon.OwnerStateObject = ref(11)
        enemy.GetPrimaryWeapon = lambda:weapon
        self.med.history.units[11] = enemy
        self.med.visible.extend([ref(10),ref(11)])
        self.markers.insert(0, ref(21))
        self.begin()
        self.assertEqual(56, self.d.PriceAttack(self.s, self.wait, 10, 44, .8, False))
        self.assertEqual((20, 2, 12), (self.d.BestShot.CivilianID, self.d.BestShot.Count, self.d.BestShot.Credit))
        self.assertGreater(self.d.WithCredit(105, 30), self.d.WithCredit(91, 30))
        self.assertLess(self.d.WithCredit(105, 30), 107)
        self.assertEqual(188, self.d.WithCredit(188, 30))

    def test_incomplete_or_stale_snapshot(self):
        """A missing source, budget, inactive player or changed frame cannot justify promotion."""
        for case, reason in [('unknown','unknown'),('budget','budget'),('priority','priority'),
                             ('none','no_markers'),('empty','no_sources'),('actor','unknown'),('off','unknown')]:
            with self.subTest(case=case):
                self.setUp()
                if case == 'unknown':
                    self.med.visible.append(ref(1019))
                elif case == 'budget':
                    self.med.visible *= 17
                elif case == 'none':
                    self.markers.clear()
                elif case == 'empty':
                    self.med.visible.clear()
                elif case == 'actor':
                    self.s.owner = 2
                elif case == 'off':
                    self.c.state.bEnabled = False
                self.assertEqual(reason, self.begin(case == 'priority'))
                self.assertFalse(self.d.Risks)
        self.setUp()
        self.begin()
        self.c.frame = object()
        self.note()
        self.assertFalse(self.d.Delays)
        self.assertEqual(44, self.d.PriceAttack(self.s, self.wait, 10, 44, .8, True))

    def test_real_blue_cost_and_order(self):
        """Move when a wait spends the last blue AP. Keep the existing plan with a retained blue move."""
        for points, should_move, ap in [(('standard',),True,0), (('standard','standard'),False,1),
                                        (('standard','runandgun'),True,0)]:
            with self.subTest(points=points):
                self.setUp()
                self.s.ActionPoints = RouteCandidateArray(points)
                self.begin()
                self.note(50.5)
                self.c.add_path(self.c.first.TileLocation, rescue.tile(1), 2)
                self.c.exposure[1,0,1] = 2
                result = self.c.decide(50.5)
                self.assertEqual(('civilian_progress' if should_move else 'existing_rank'), result[0])
                self.assertEqual((ap, 103), (self.d.BestRoute.AP,self.d.BestRoute.WaitID))
                self.assertAlmostEqual(5 if should_move else 0, self.d.BestRoute.Credit)
                self.assertEqual(list(points), self.s.ActionPoints)

    def test_overwatch_ruler_and_route_refusals(self):
        """Do not grant follow-up AP after a ruler, an unsupported cost or a native veto."""
        self.begin()
        self.note(0)
        self.offer.AvailableCode = 'AA_NoTargets'
        self.note()
        self.assertFalse(self.d.Delays)
        self.offer.AvailableCode = 'AA_Success'
        self.note(22, False)
        self.note(12)
        wait, = self.d.Delays
        self.assertEqual('overwatch',wait.Kind)
        self.assertEqual(-1,self.d.AfterWait(wait,self.med.move,True))
        self.s.ActionPoints = RouteCandidateArray(['standard'])
        self.assertEqual(0,self.d.AfterWait(wait,self.med.move,True))
        self.med.move_cost.Class = 'Other'
        self.assertEqual(-1,self.d.AfterWait(wait,self.med.move,True))
        self.c.exposure[4,0,1] = 8.1
        self.assertEqual('existing_rank',self.c.decide(22)[0])
        self.assertFalse(self.d.BestRoute.ActorID)
        self.setUp()
        self.med.ruler = True
        self.begin()
        self.note()
        self.assertEqual(-1,self.d.AfterWait(self.d.Delays[0],self.med.move,True))

    def prepare_combat(self, reload_score=35, hit=25, points=('standard',), reverse=False):
        """Install two current, owned slots. Only the self score and native previews come from doubles."""
        fx = self.fx
        fx.attacker.owner = 1
        fx.attacker.ActionPoints = RouteCandidateArray(points)
        fx.attacker.FindAbility = self.s.FindAbility
        self.select(fx.attacker)
        fx.ability.bRemoved = False
        fx.ability.GetMyTemplateName = lambda:'PistolStandardShot'
        fx.tpl.AbilityCosts = UCArray([costs.COST(types=('standard',), bConsumeAllPoints=True,
                                                  Class='X2AbilityCost_QuickdrawActionPoints')])
        fx.defaults.AttackAbilities = UCArray(['PistolStandardShot'])
        fx.defaults.SupportAbilities = fx.defaults.HunkerAbilities = UCArray()
        fx.objects[103] = self.wait
        fx.actions.append(self.offer)
        if reverse:
            fx.actions.reverse()
        fx.preview[10] = (5,5,0,hit,0)
        fx.env.update(ReadCache=lambda _:NS(AvailableActions=fx.actions,UnitObjectRef=ref(1),
                                           LastUpdateHistoryIndex=self.med.history.index),
                      ScoreSelfAction=lambda *_:(reload_score,0),FindSelfTarget=lambda *_:0)
        fx.env['Civilian'].IsNearRescueCivilian = lambda *_:True
        self.begin(actor=fx.attacker)

    def combat(self, margin=0, last=0):
        """Run the actual combat scan, price attack and wait, then return the winning ID and score."""
        ok, action, _, score = self.fx.choose(include_defense=True, CivilianMargin=margin,
            ContactHistoryIndex=self.med.history.index, CivilianDelay=self.d, FinalCivilianThreatID=last)
        self.assertTrue(ok)
        return action.AbilityObjectRef.ObjectID, score

    def test_same_shot_and_reload_in_both_orders(self):
        """A last opportunity beats reloading. A paid reload can keep the legal pistol shot."""
        for reverse in (False,True):
            for points, winner, ap in [(('standard',),120,0), (('standard','standard'),103,1),
                                       (('standard','move'),120,0)]:
                with self.subTest(points=points,reverse=reverse):
                    self.setUp()
                    self.prepare_combat(reverse=reverse, points=points)
                    chosen, score = self.combat()
                    self.assertEqual((winner,ap),(chosen,self.d.BestShot.AP))
                    self.assertAlmostEqual(38.95 if chosen == 120 else 42.5,score)
                    self.assertEqual(list(points),self.fx.attacker.ActionPoints)
                    self.assertEqual(1,len(self.d.Delays))
                    self.assertAlmostEqual(7.5,self.d.BestShot.Credit)

    def test_occlusion_changes_the_winning_action(self):
        """A wall blocks the threat to the civilian without changing the player's native shot."""
        self.med.occluded.append(self.c.first.TileLocation)
        self.prepare_combat()
        self.assertEqual((103,35),self.combat())
        self.assertEqual('no_direct',self.d.Gate)
        self.assertFalse(self.d.BestShot.ActorID)
        self.assertEqual(120,self.combat(margin=1)[0])
        self.fx.actions[0].AvailableCode = 'AA_NoTargets'
        self.assertEqual((103,35),self.combat())

    def test_no_intervention_and_vetoes(self):
        """Reuse only fresh player slots and known AP. Do not book damage on a graze."""
        for event, gate in [('target','no_intervention'),('graze','no_intervention'),
                            ('upgrade','compared'),('hazard','compared')]:
            with self.subTest(event=event):
                self.setUp()
                self.prepare_combat(points=('standard','standard'))
                if event == 'target':
                    self.fx.actions[0].AvailableCode = 'AA_NoTargets'
                elif event == 'graze':
                    self.fx.preview[10]=(5,5,0,25,25)
                elif event == 'upgrade':
                    self.item.cost = -1
                else:
                    self.med.stationary_hazard = True
                chosen, _ = self.combat()
                self.assertEqual(120 if gate == 'compared' else 103,chosen)
                action = next(a for a in self.fx.actions if a.AbilityObjectRef.ObjectID == chosen)
                self.assertIn('delay_gate='+gate,self.d.Describe(True,False,False,'',action,0,False))
                if event == 'upgrade':
                    self.assertEqual(-1,self.d.BestShot.AP)

    def test_civilian_ring_competes_with_real_shot_and_last_enemy(self):
        """Compare a real legal shot with the actual route and keep the last-enemy exception."""
        self.prepare_combat(hit=80)
        self.c.squad_units = [self.fx.attacker]
        self.fx.attacker.GetVisualizer = self.s.GetVisualizer
        self.fx.attacker.TileLocation = self.s.TileLocation
        self.fx.attacker.IsConcealed = lambda:False
        self.c.exposure[4,0,1] = 4
        chosen, score = self.combat()
        self.assertEqual(120,chosen)
        result = self.c.decide(score)
        self.assertEqual('civilian_rescue',result[0])
        self.assertEqual(('ring',20,10), (self.d.BestRoute.Kind,self.d.BestRoute.CivilianID,self.d.BestRoute.SourceID))
        self.assertGreater(result[1], score)
        self.c.exposure[4,0,1] = 8.1
        self.assertEqual('existing_rank',self.c.decide(score)[0])
        self.fx.preview[10]=(5,5,0,100,0)
        self.assertEqual(188,self.combat(last=10)[1])
        self.assertEqual('priority',self.d.Plan(True,False,False,'',self.offer,0,True))
        self.assertEqual('no_order',self.d.Plan(False,False,False,'',self.offer,0,False))

    def records(self, record_on=True):
        """Join native combat, the existing squad route scan, the deferred marker and a separate receipt."""
        self.prepare_combat()
        action_id, score = self.combat()
        self.assertEqual(120, action_id)
        actor = self.fx.attacker
        actor.GetVisualizer = self.s.GetVisualizer
        actor.TileLocation = self.s.TileLocation
        actor.IsConcealed = lambda:False
        self.c.squad_units = [actor]
        self.c.exposure[4,0,1] = 8.1
        self.c.add_path(self.c.second.TileLocation, rescue.tile(0,1), 2)
        self.c.exposure[0,1,1] = 8
        self.c.cache.GetAllPathableTiles = lambda *_:None
        action = self.fx.actions[0]
        result = self.c.decide(score)
        planner, value, _, _, _, _, evidence = result
        budget = recording.RecorderBudgetTests()
        budget.setUp()
        logs, state = budget.install_recorder(100)
        frame = self.med.history.index
        state['Emit']('start', '|player=1|revision=mission-report-v158')
        state['Emit']('decision', f'|turn=3|history={frame}')
        prefix = MAIN.index('if (MissionRecorder != none && CivilianDelay != none)')
        body = MAIN[prefix:MAIN.index(';',prefix)+1].replace('CivilianEvidence @','CivilianEvidence + " " +')
        env = dict(MissionRecorder=budget.recorder if record_on else None, CivilianDelay=self.d,
                   bHavePlan=True,bMove=planner.startswith('civilian_'), bArea=False, BestMovePlanner=planner,
                   BestAction=action, BestTargetIndex=0, bAnyReadyObjective=False, bSquadUrgentHealAvailable=False)
        details = compile_fragment('Evidence','CivilianEvidence',body+'return CivilianEvidence;',env)(evidence)
        self.c.emit_civilian((*result[:6],details),env['MissionRecorder'])
        self.assertEqual(2,len(logs))
        state['Emit']('chosen',f'|kind=action|unit=1|target=10|ability=PistolStandardShot|ability_id=120'
                      f'|accepted=True|turn=3|history_before={frame}')
        budget.recorder.FlushRoutineOverwatchMarkers()
        state['Emit']('result',f'|source_scope=friendly|source=1|target=10|ability=PistolStandardShot'
                      f'|ability_id=120|turn=3|history={frame+1}|hit=eHit_Miss')
        return (planner, value, action_id), '\n'.join(logs)

    @staticmethod
    def read(text):
        """Pair only actual observed native responses, never a forecast with a later unbound action."""
        report = LOG.analyze_logs([('Launch.log',text)])
        row, = report['sessions'][0]['decision_evidence']['decisions']
        return row,LOG.human_summary(report)

    def test_decision_to_report_and_missing_evidence(self):
        """Keep chosen order, missed result and optional evidence distinct across recording modes."""
        order, text = self.records()
        self.assertEqual(('existing_rank',38.95,120),order)
        row, human = self.read(text)
        self.assertEqual(('matched_result',5),(row['status'],row['result_seq']))
        delay = row['civilian_delay']
        self.assertEqual(('counter',10,20,0),(delay['plan'],delay['source'],delay['civilian'],delay['counter']['ap']))
        self.assertEqual(103,delay['wait']['ability'])
        self.assertIn('order=PistolStandardShot response=matched_result',human)
        self.assertEqual('accepted_no_result',self.read(text.rsplit('\n',1)[0])[0]['status'])
        self.assertEqual('rejected',self.read(text.replace('accepted=True','accepted=False'))[0]['status'])
        for before, after in [('counter_count=1','counter_count=2'), ('counter_credit=7','counter_credit=70'),
                              ('counter_ap=0','counter_ap=2'), ('wait_kind=reload','wait_kind=other'),
                              ('delay_plan=counter','delay_plan=unknown'), ('probe_player=1','probe_player=2'),
                              ('v158','v157')]:
            with self.subTest(after=after):
                self.assertIn(before,text)
                self.assertNotIn('civilian_delay',self.read(text.replace(before,after))[0])
        self.setUp()
        silent, logs = self.records(False)
        self.assertEqual(order,silent)
        self.assertNotIn('civilian_choice',logs)

    def test_strike_component_and_blocked_melee(self):
        """A possible future advance, wall or unrelated weapon cannot stand in for direct melee range."""
        for radius, blocked, weapon, gate in [(2, False, 40, 'direct'), (1, False, 40, 'no_direct'),
                                              (2, True, 40, 'no_direct'), (2, False, 41, 'unknown')]:
            with self.subTest(radius=radius,blocked=blocked,weapon=weapon):
                self.setUp()
                self.weapon.ObjectID = 40
                self.med.hostile.IsMeleeOnly = lambda:True
                strike = NS(SourceWeapon=ref(weapon),GetMyTemplate=lambda:NS(AbilityMultiTargetStyle=None))
                self.med.hostile.melee = (12,strike,radius)
                if blocked:
                    self.med.occluded.append(self.c.first.TileLocation)
                self.assertEqual(gate,self.begin())

    def test_reserved_route_through_record_and_analysis(self):
        """Compare a real supplemental endpoint against an empty reload at the exposure boundary."""
        self.s.ActionPoints = RouteCandidateArray(['standard'])
        self.begin()
        self.note()
        self.c.waypoints.clear()
        self.s.cache = self.c.squad_cache(self.s)
        self.s.GetVisualizer = lambda:NS(m_kReachableTilesCache=self.s.cache,GetMobility=lambda:8.)
        self.s.cache.tiles = [rescue.tile(1)]
        self.s.cache.costs[1,0] = 8
        self.c.exposure[1,0,1] = 8
        self.c.env['ChooseCivilianAlternative'].__globals__['ActionPointsAfterBlueMove'] = self.c.env['ActionPointsAfterBlueMove']
        result = self.c.decide(35)
        self.assertEqual(('civilian_progress',39,20),result[:3])
        self.assertEqual(1,self.s.cache.BuildPathToTile.call_count)
        desc = self.d.Describe(True,False,True,result[0],self.offer,0,False)
        budget = recording.RecorderBudgetTests()
        budget.setUp()
        logs,state = budget.install_recorder(100)
        frame = self.med.history.index
        state['Emit']('start','|player=1|revision=mission-report-v158')
        state['Emit']('decision',f'|turn=3|history={frame}')
        self.c.emit_civilian((*result[:6],result[6]+' '+desc),budget.recorder)
        state['Emit']('chosen',f'|kind=move|unit=1|accepted=False|turn=3|history_before={frame}|x=1|y=0|z=1')
        budget.recorder.FlushRoutineOverwatchMarkers()
        row, summary = self.read('\n'.join(logs))
        self.assertEqual('rejected',row['status'])
        self.assertEqual(1,row['civilian_probes']['alternate_probes'])
        self.assertEqual(5,row['civilian_delay']['route']['lost_credit'])
        self.assertIn('plan=civilian_progress',summary)
        self.assertEqual(1,self.s.cache.BuildPathToTile.call_count)

    def test_final_enemy_and_frame_guards(self):
        """A last-hostile shot keeps its own policy. Paused and stale scans never promise follow-ups."""
        self.begin(last=10)
        desc = self.d.Describe(True,False,False,'',self.fx.actions[0],0,False)
        self.assertIn('delay_gate=final_target delay_plan=last_hostile',desc)
        self.c.active.Pauser = object()
        self.assertFalse(self.d.Current(self.s))
        self.c.active.Pauser = None
        self.c.active.player = 2
        self.assertFalse(self.d.Current(self.s))
        self.setUp()
        self.prepare_combat()
        self.assertFalse(self.fx.choose(include_defense=True, CivilianMargin=0, CivilianDelay=self.d,
                                        ContactHistoryIndex=self.med.history.index+1)[0])
        self.assertFalse(self.d.Delays)
        self.assertFalse(self.d.BestShot.ActorID)
