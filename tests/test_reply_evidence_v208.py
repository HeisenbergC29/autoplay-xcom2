"""Cross-check protective decisions with the versioned report reader using synthetic states."""
from types import SimpleNamespace as NS
import unittest

import test_aid_recipients_v153 as aid
import test_squad_survival_v206 as survival
import test_wounded_lines_v154 as wounded
from test_live_unit_stats import UCArray
from test_mission_log import LOG


class ReplyTests(unittest.TestCase):
    """Cover both a surviving firearm reply and the lost last shot against a cone."""

    def test_pull_and_aid(self):
        """Reproduce the v207 tie without a future hit and follow the chosen slot through logging."""
        f = survival.SurvivalTests()
        f.setUp()
        cost = NS(Class='points', iNumPoints=1, bConsumeAllPoints=False)
        template = NS(AbilityCosts=UCArray([cost]))
        f.objects[55] = NS(ObjectID=55, bRemoved=False, OwnerStateObject=NS(ObjectID=9),
                           GetMyTemplateName=lambda: 'GetOverHere', GetMyTemplate=lambda: template)
        gun = NS(Aim=0, BaseDamage=NS(Crit=2, DamageType='Projectile'))
        f.foe.GetPrimaryWeapon = lambda: NS(Ammo=1, GetMyTemplate=lambda: gun)
        f.foe.IsMeleeOnly = lambda: False
        f.foe.GetCurrentStat = lambda _: 75
        f.env.update(X2Ability_Viper=NS(GetOverHereAbilityName='GetOverHere'),
                     APX_AidExposure=NS(HitDependentPull=lambda _: True), X2AbilityCost_ActionPoints=lambda x: x,
                     X2WeaponTemplate=lambda x: x, CivilianThreatHit=lambda *_: 5, eStat_HP=0, eStat_ShieldHP=1,
                     eStat_Offense=2, eStat_Defense=2, FClamp=lambda x, lo, hi: min(hi, max(x, lo)))
        survival.method('MissionPlanner', 'CanFireAfterPullMiss', 'Enemy', f.env,
                        changes=[("class'X2AbilityCost_ActionPoints'", "'points'")])
        survival.method('MissionPlanner', 'AidPreventedHit', 'Soldier,Enemy,Weapon,Tile,Defense', f.env, 'Angle=0;')
        price = survival.method('MissionPlanner', 'AidGunValue', 'Soldier,Enemy,Tile,Defense', f.env)
        for actor in (f.a, f.b):
            actor.GetCurrentStat = lambda stat: (5, 0, 0)[stat]
            actor.GetMyTemplate = lambda: NS(bCanTakeCover=False)
        f.b.NumActionPoints = lambda: 0
        for consumes, expected in ((True, 8.75), (False, 13.125)):
            cost.bConsumeAllPoints = consumes
            self.assertEqual(expected, price(f.b, f.foe, 0, 20))
            self.assertEqual(8.75, price(f.a, f.foe, 0, 20))
            scene = aid.exposure.AidExposureTests()
            scene.setUp()
            case = aid.orders.Encounter(targets=(11, 12), fixture=scene.fx)
            case.f.exposed.update({0: 64.4, 10: 64.4})
            case.f.source.last_kit = True
            case.t.APX_MissionPlanner.AidGunValue = lambda u, *_: price(f.a if u.ObjectID == 11 else f.b, f.foe, 0, 20)
            view = aid.observer(case)
            aid.scan(case, view)
            view.Queue(case.t.MissionRecorder)
            offer, = aid.report(case.f.records, revision=208)[0]['aid_review']['offers']
            self.assertEqual(0 if consumes else 1, offer['winner']['index'])
            if consumes:
                self.assertIn('aid_review', aid.report(case.f.records, revision=207)[0])
                self.assertNotIn('aid_review', aid.report(case.f.records, revision=206)[0])
            else:
                self.assertNotIn('aid_review', aid.report(case.f.records, revision=207)[0])
        f.objects[55].bRemoved = True
        self.assertEqual(8.75, price(f.b, f.foe, 0, 20))

    def test_price_bounds(self):
        """Reject a fabricated bonus even when it fits the maximum nominal hit."""
        for gun in (8.75, 6.75, 5.1):
            self.assertTrue(LOG.EVIDENCE.aid_gun_price(gun, 20, 'mission-report-v207'))
        for gun in (8.742, -1, 15.1):
            self.assertFalse(LOG.EVIDENCE.aid_gun_price(gun, 20, 'mission-report-v208'))
        self.assertFalse(LOG.EVIDENCE.aid_gun_price(9, 10, 'mission-report-v208'))

    def test_lost_shot(self):
        """Keep retreat if a lethal lane ends, the heal vanishes or there is no partner."""
        route = wounded.Route()
        route.unit.ActionPoints.pop()
        route.values = {21: 28.52, 22: 24}
        enemy = route.fx.enemy
        enemy.IsMeleeOnly = enemy.IsAlive = lambda: True
        enemy.AffectedByEffects = UCArray([1])
        enemy.GetReference = lambda: NS(ObjectID=21)
        route.fx.enemies[22].IsMeleeOnly = lambda: True
        route.unit.GetCurrentStat = lambda s: int(s == 'eStat_HP')
        env = dict(UCArray=UCArray, APX_SquadPlanner=NS(CountRangedOpeningSupport=lambda u,e,now: int(funded and now)),
                   XCOMHISTORY=route.history, float=float, FMin=min, Tick=lambda *_: 'turn_begin',
                   NewScan=lambda: NS(Evaluate=lambda *_: True, Threat=lambda: next(threats)))
        price = survival.method('RepositionPlanner', 'LostVolleyCost', 'Soldier,Lines,Destination,HistoryIndex,Shot', env,
            'Contact=UCArray();', [('new class\'APX_ConeReplies\'', 'NewScan()'),
            ('APX_RegenerationChoice.ReadTick(`XCOMHISTORY, Enemy, Heal, TickDetail)', 'Tick(Enemy)')])
        route.fx.compare_with_lines.__globals__['LostVolleyCost'] = price
        for funded, heal, level, cost in ((True, 2, 2, 10), (True, 2, 0, 0), (False, 2, 2, 0),
                                         (True, 0, 2, 0), (True, 2, -1, 0)):
            threats = iter((2, level))
            env['Heal'] = heal
            score, detail = route.compare(50.8527, 103.9271, 75.7703)
            self.assertAlmostEqual(50.8527 - cost, score)
            row, = wounded.analyze([detail], revision=208)[0]['wounded_shots']
            self.assertEqual(cost, row.get('lost_volley', 0))
            if cost:
                self.assertLess(score, 42.52)
                self.assertNotIn('wounded_shots', wounded.analyze([detail], revision=207)[0])


class ImpactEvidence(unittest.TestCase):
    """Resolve the two report ambiguities without fabricating unit stats or additional losses."""

    def evidence(self, rows):
        """Join through the frame reader and return the independent accounting total."""
        links = list(LOG.DAMAGE.terrain_links(rows))
        LOG.DAMAGE.explain_impacts(rows, links)
        return links[0], LOG.DAMAGE.impact_totals(rows, links)

    def test_early_reaction_and_claws(self):
        """Require one matching source and target. An area hit belongs to the victim despite target zero."""
        impact = dict(event='impact_delta', seq=1, history=412, target=21, source_ref=11, damage_context='ability',
                      hp_before=4, hp_after=0, template='PsiZombieCivilian', cosmetic=False, local_owner=False,
                      hits_lower_bound=1, removed=False, x=1, y=2, z=0)
        kill = dict(event='result', seq=2, history=412, target=21, source=11, source_scope='friendly',
                    ability='OverwatchShot', hit='eHit_Success', target_group=3, interruption='eInterruptionStatus_None',
                    target_alive_after=False, target_hp_before=4, target_hp_after=0)
        self.assertEqual(4, self.evidence([impact, kill])[1]['visible_enemy']['loss'])
        for bad in ([impact, kill, kill], [impact, kill | dict(source=12)], [impact | dict(template='Civilian'), kill]):
            self.assertEqual(4, self.evidence(bad)[1]['unknown']['loss'])
        native = dict(event='damage_result', seq=3, history=1323, target=11, source=21, ability='ScythingClaws',
                      ability_id=71, target_hp_before=5, target_hp_after=1, direct_result=True, health_delta_scope='frame',
                      effect_lookup='TELT_AbilityMultiTargetEffects', damage_context='ability', native_hp_damage=4)
        rows = [dict(event='unit', id=11, scope='friendly'), impact | dict(history=1323, source_ref=21,
                target=11, template='Soldier', local_owner=True, hp_before=5, hp_after=1),
                kill | dict(history=1323, target=0, hit='eHit_Miss', source=21, ability='ScythingClaws'), native]
        link, totals = self.evidence(rows)
        self.assertEqual(('ScythingClaws', 4), (link['area_ability'], totals['friendly']['loss']))
        self.assertNotIn('area_ability', self.evidence(rows + [native])[0])
