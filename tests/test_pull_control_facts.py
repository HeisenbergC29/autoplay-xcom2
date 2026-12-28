"""#155: actual authorized installed pull/control reader with stock SDK doubles.

Metadata and current history only. No native targeting, ability activation,
enemy readiness, or game simulation.
"""
from types import SimpleNamespace as NS
from unittest.mock import Mock
import unittest

import test_unit_abilities as abilities
from test_live_unit_stats import SOURCE, UCArray
from test_poison_field_facts import cast_as, effect
from test_ui_gating import function_body


def on_hit(**fields):
    """Model the SDK deterministic on-hit defaults without calling any effect."""
    return dict(bApplyOnHit=True, bApplyOnMiss=False, ApplyChance=0, ApplyChanceFn=None,
                TargetConditions=UCArray()) | fields


def grant(**overrides):
    """Use one unconditional source grant of the dedicated native point."""
    fields = on_hit(NumActionPoints=1, PointType="gohbind", bApplyOnlyWhenOut=False, SkipWithEffect=UCArray())
    return effect("X2Effect_GrantActionPoints", **(fields | overrides))


def bind_cost(**overrides):
    """Allow the dedicated point alongside ordinary AP as in CreateBindAbility."""
    fields = dict(iNumPoints=1, bMoveCost=False, bFreeCost=False, bAddWeaponTypicalCost=False,
                  bConsumeAllPoints=True, AllowedTypes=UCArray(["standard","gohbind"]))
    return effect("X2AbilityCost_ActionPoints", **(fields | overrides))


def pull_effect(**overrides):
    """Exact stock displacement with independently loaded on-hit/landing properties."""
    fields = on_hit(RequireVisibleTile=False)
    fields.update(overrides)
    return effect("X2Effect_GetOverHere", **fields)


def immediate(name="Bind", **overrides):
    """Exact declared source-to-same-target immediate activation."""
    fields = on_hit(AbilityName=name, ActivateAbilityOnTarget=False,
                  EffectTargetOnly=True, bApplyOnHit=True, EffectAddedFn=object())
    fields.update(overrides)
    return effect("X2Effect_ImmediateAbilityActivation", **fields)


def bound(**overrides):
    """Bound-status declaration from the loaded stock stat-change mechanism."""
    fields = on_hit(EffectName="Bind", bApplyOnHit=True, EffectAddedFn=object(),
                  m_aStatChanges=UCArray([NS(StatType="eStat_Mobility",
                      ModOp="MODOP_PostMultiplication", StatAmount=0.0)]))
    fields.update(overrides)
    return effect("X2Effect_PersistentStatChange", "X2Effect_Persistent", **fields)


def sustained(**overrides):
    """The actual sustained effect links its target cleanup to the bound status."""
    fields = on_hit(EffectName="BindSustainedEffect", SustainedAbilityName="BindSustained", bApplyOnHit=True,
                  EffectsToRemoveFromTarget=UCArray(["Bind"]))
    fields.update(overrides)
    return effect("X2Effect_ViperBindSustained", "X2Effect_Sustained",
                  "X2Effect_Persistent", **fields)


def properties(minimum=None, maximum=None, **overrides):
    """Nominal world-unit constraints and selected stock target-property flags."""
    fields = dict(ExcludeDead=True, ExcludeRobotic=True, ExcludeAlien=True,
                  ExcludeFriendlyToSource=True, ExcludeLargeUnits=False,
                  ExcludeCivilian=False, ExcludeImpaired=False,
                  ExcludeCosmetic=True, ExcludeInStasis=True,
                  RequireWithinMinRange=minimum is not None, WithinMinRange=minimum or 0,
                  RequireWithinRange=maximum is not None, WithinRange=maximum or 0)
    fields.update(overrides)
    return effect("X2Condition_UnitProperty", **fields)


def visibility(**overrides):
    """Exact target visibility metadata, independent of actual LOS."""
    fields = dict(bRequireGameplayVisible=True, bRequireLOS=False,
                  bRequireBasicVisibility=False, bCannotPeek=False,
                  bRequireNotMatchCoverType=False, TargetCover="CT_Standing",
                  bAllowSquadsight=False, bActAsSquadsight=False, bVisibleToAnyAlly=False,
                  bExcludeGameplayVisible=False, bDisablePeeksOnMovement=False, bNoEnemyViewers=False,
                  RequireGameplayVisibleTags=UCArray(), bRequireMatchCoverType=False)
    fields.update(overrides)
    return effect("X2Condition_Visibility", **fields)


def exclusions(*names):
    """Stock effect exclusions, not an inspection of the current target's effects."""
    return effect("X2Condition_UnitEffects",
                  ExcludeEffects=UCArray([NS(EffectName=name) for name in names]))


def neighbor(visible=False):
    """Native shooter requirement for a free neighboring tile."""
    return effect("X2Condition_UnblockedNeighborTile", RequireVisible=visible)


def template(name, target=(), shooter=(), conditions=(), shooter_conditions=(),
             multi=(), target_style=None):
    """Build a loaded template with no private runtime action interfaces."""
    obj = abilities.template(name, target=target, multi=multi, shooter=shooter)
    obj.AbilityTargetConditions = UCArray(conditions)
    obj.AbilityShooterConditions = UCArray(shooter_conditions)
    obj.AbilityTargetStyle = (effect("X2AbilityTarget_Single",
        OnlyIncludeTargetsInsideWeaponRange=False) if target_style is None else target_style)
    return obj


def pull_template(name="GetOverHere", followup="Bind", **kwargs):
    """Stock declarations; ranges are from supplied WOTC config, not production constants."""
    target = [pull_effect()]
    if followup is not None:
        target.append(immediate(followup))
    fields = dict(target=target,
                  shooter=[grant()],
                  conditions=[properties(288, 1152), exclusions("Bind", "CarryUnit", "VoidConduit"),
                              visibility()],
                  shooter_conditions=[properties(), neighbor()])
    fields.update(kwargs)
    return template(name, **fields)


def bind_template(name="Bind", **kwargs):
    """Stock-style followup with independent range and bound/sustained declarations."""
    fields = dict(target=[bound(), sustained(), effect("X2Effect_ApplyWeaponDamage"),
                          effect("X2Effect_ApplyDirectionalWorldDamage")],
                  conditions=[properties(maximum=96), exclusions("Bind", "CarryUnit", "VoidConduit"),
                              visibility(bCannotPeek=True, bRequireNotMatchCoverType=True)],
                  shooter_conditions=[properties()])
    fields.update(kwargs)
    result = template(name, **fields)
    result.AbilityCosts = UCArray([bind_cost()])
    result.AbilityToHitCalc = NS(Class="X2AbilityToHitCalc_DeadEye")
    return result


class PullControlFactsTests(unittest.TestCase):
    """Execute every new helper through direct tests and the normal public entry."""

    def setUp(self):
        """Install the existing authorized history/ability reader and native metadata doubles."""
        self.fixture = abilities.InstalledAbilityTests()
        self.fixture.setUp()
        self.uc = self.fixture.uc
        self.fixture.enemy.FindAbility = Mock(return_value=NS(ObjectID=0))
        native_names = ("X2Effect_GetOverHere", "X2Effect_ImmediateAbilityActivation",
                        "X2Effect_ViperBindSustained", "X2Effect_PersistentStatChange",
                        "X2Effect_ApplyWeaponDamage", "X2Effect_ApplyDirectionalWorldDamage",
                        "X2Effect_GrantActionPoints", "X2Effect_Knockback", "X2AbilityCost_ActionPoints",
                        "X2Effect_ApplyPoisonToWorld", "X2Condition_UnitProperty",
                        "X2Condition_Visibility", "X2Condition_UnitEffects",
                        "X2Condition_UnblockedNeighborTile", "X2AbilityTarget_Single")
        self.uc.update(NativeClasses={name: NS(Name=name) for name in native_names},
                       BoundStatusName="Bind", CarryStatusName="CarryUnit", VoidConduitStatusName="VoidConduit",
                       eStat_Mobility="eStat_Mobility", PullPoint="gohbind",
                       MODOP_PostMultiplication="MODOP_PostMultiplication",
                       CT_Standing="CT_Standing", FMax=max, FMin=min)
        for name in native_names + ("X2Effect_Persistent",):
            self.uc[name] = cast_as(name)

    def install(self, aid, tpl, unit=None):
        """Install one real ability reference and expose its stored native template name."""
        unit = self.fixture.enemy if unit is None else unit
        ability = self.fixture.install(unit, aid, tpl)
        ability.ObjectID = aid
        ability.GetMyTemplateName = Mock(return_value=tpl.DataName if tpl is not None else "")
        return ability

    def read(self, index=None, subject=21, observer=11, arrays=None):
        """Run actual public reader and verify all parallel output dimensions."""
        arrays = [UCArray() for _ in range(6)] if arrays is None else arrays
        history = self.fixture.history
        ok = self.uc["ReadUnitPullFacts"](history,
            history.index if index is None else index, observer, subject, *arrays)
        ids, names, linked, values, statuses, gates = arrays
        self.assertEqual(len(ids),len(gates))
        width = self.uc["PullFactCount"]
        self.assertEqual(len(ids), len(names))
        self.assertEqual(len(ids), len(linked))
        self.assertEqual(len(ids)*width, len(values))
        self.assertEqual(len(values), len(statuses))
        rows = [NS(id=aid, name=names[i], followup=linked[i], gate=gates[i],
                   values=values[i*width:(i+1)*width],
                   status=statuses[i*width:(i+1)*width]) for i, aid in enumerate(ids)]
        return ok, rows

    def fact(self, row, name):
        """Return a scalar and its independent status."""
        index = self.uc["Pull" + name]
        return row.values[index], row.status[index]

    def test_exact_effect_index_and_unknown_effects(self):
        """Only explicit exact pull/activation declarations qualify; subclasses stay unknown."""
        find = self.uc["FindPullDeclaration"]
        known = self.uc["KnownOtherPullEffect"]
        damage = effect("X2Effect_ApplyWeaponDamage")
        self.assertTrue(known(damage))
        self.assertFalse(known(None))
        self.assertFalse(known(effect("CustomDamage", "X2Effect_ApplyWeaponDamage")))
        for effects, pull, link in (([], -2, -2), ([damage], -2, -2),
                ([effect("X2Effect_Knockback")], -2, -2),
                ([effect("UnknownEffect")], -1, -1), ([None], -1, -1),
                ([damage,pull_effect(),immediate()], 1, 2),
                ([effect("UnknownEffect"),pull_effect(),immediate()], 1, 2),
                ([pull_effect(),pull_effect()], -1, -2),
                ([effect("CustomPull","X2Effect_GetOverHere")], -1, -1),
                ([pull_effect(),effect("CustomLink","X2Effect_ImmediateAbilityActivation")], 0, -1),
                ([pull_effect()]*33,-1,-1)):
            with self.subTest(pull=pull,link=link):
                self.assertEqual(pull,find(UCArray(effects),False))
                self.assertEqual(link,find(UCArray(effects),True))

    def control_status(self, template):
        """Check the same mapping from detailed reason to public state as the reader."""
        return self.uc["ControlStatus"](self.uc["DeclaredBindControl"](template))

    def test_control_requires_actual_bound_properties(self):
        """A renamed native chain is supported, a hollow bind declaration is not."""
        verify = self.uc["BoundStatusGate"]
        classify = self.control_status
        self.assertEqual("declared",verify(bound()))
        for candidate in (None, bound(EffectName="Other"), bound(bApplyOnHit=False),
                          bound(EffectAddedFn=None), bound(m_aStatChanges=UCArray()),
                          bound(m_aStatChanges=UCArray([NS(StatType="eStat_Mobility",
                                  ModOp="MODOP_PostMultiplication", StatAmount=1.0)])),
                          bound(m_aStatChanges=UCArray([NS(StatType="eStat_Offense",
                                  ModOp="MODOP_PostMultiplication", StatAmount=0.0)]))):
            self.assertNotEqual("declared",verify(candidate))
        self.assertEqual(1,classify(bind_template("RenamedControl")))
        self.assertEqual(0,classify(bind_template("RenamedControl",
            target_style=effect("CustomSelfTarget"))))
        self.assertEqual(2,classify(template("Bind",target=[effect("X2Effect_ApplyWeaponDamage")])))
        for effects in ([bound()], [sustained()], [bound(),sustained(SustainedAbilityName="")],
                        [bound(),sustained(bApplyOnHit=False)], [bound(EffectAddedFn=None),sustained()],
                        [bound(),sustained(EffectsToRemoveFromTarget=UCArray(["Other"]))],
                        [effect("CustomControl")], [None],
                        [effect("X2Effect_ApplyWeaponDamage")]*33):
            self.assertEqual(0,classify(template("Bind",target=effects)))
        self.assertEqual(0,classify(None))

    @staticmethod
    def ambiguous_bind_declarations():
        """Cases for each repeated identity, including mixed validity and derived classes."""
        derived_bound=effect("DerivedBound", "X2Effect_PersistentStatChange",
                             "X2Effect_Persistent", EffectName="Bind")
        derived_sustain=effect("DerivedSustain", "X2Effect_ViperBindSustained",
                               "X2Effect_Sustained", "X2Effect_Persistent",
                               EffectName="BindSustained")
        return (
            ("bound_duplicate", [bound(), bound(), sustained()]),
            ("sustain_duplicate", [bound(), sustained(), sustained()]),
            ("bound_conflict", [bound(), bound(bApplyOnHit=False), sustained()]),
            ("bound_wrong_multiplier", [bound(), bound(m_aStatChanges=UCArray([
                NS(StatType="eStat_Mobility", ModOp="MODOP_PostMultiplication",
                   StatAmount=1.0)])), sustained()]),
            ("sustain_conflict", [bound(), sustained(), sustained(
                EffectsToRemoveFromTarget=UCArray(["Other"]))]),
            ("sustain_name_conflict", [bound(), sustained(),
                                       sustained(SustainedAbilityName="")]),
            ("sustain_valid_but_different", [bound(), sustained(),
                                             sustained(SustainedAbilityName="OtherTick")]),
            ("both_duplicated", [bound(), sustained(), bound(), sustained()]),
            ("derived_bound", [bound(), derived_bound, sustained()]),
            ("derived_sustain", [bound(), sustained(), derived_sustain]),
            ("other_class_same_bound_identity", [bound(), sustained(),
                effect("X2Effect_Persistent", EffectName="Bind")]),
        )

    def test_duplicate_and_conflicting_bind_declarations(self):
        """One valid match cannot hide a second declaration of the same identity."""
        classify=self.control_status
        for label, entries in self.ambiguous_bind_declarations():
            for ordered in (entries, list(reversed(entries))):
                with self.subTest(case=label, reversed=ordered is not entries):
                    self.assertEqual(0, classify(bind_template(target=ordered)))
        # A distinct persistent status or unrelated opaque effect does not
        # erase the supported positive pair; it still cannot prove completeness.
        self.assertEqual(1, classify(bind_template(target=[
            bound(), sustained(), bound(EffectName="DifferentStatus")])))
        self.assertEqual(1, classify(bind_template(target=[
            bound(), sustained(), effect("UnknownUnrelated")])))
        self.assertEqual(1, classify(bind_template("RenamedControl")))

    def test_e2e_ambiguous_control_preserves_independent_pull_facts(self):
        """Read installed rows; known independent facts survive control ambiguity."""
        opener=self.install(101,pull_template())
        control=self.install(102,bind_template())
        renamed_opener=self.install(103,pull_template("RenamedPull","RenamedControl"))
        renamed_control=self.install(104,bind_template("RenamedControl"))
        ok, baseline=self.read()
        self.assertTrue(ok)
        for label, entries in self.ambiguous_bind_declarations():
            for ordered in (entries,list(reversed(entries))):
                with self.subTest(case=label, reversed=ordered is not entries):
                    control.GetMyTemplate.return_value=bind_template(target=ordered)
                    renamed_control.GetMyTemplate.return_value=bind_template(
                        "RenamedControl",target=ordered)
                    ok,rows=self.read()
                    self.assertTrue(ok)
                    self.assertEqual(4,len(rows))
                    for i,row in enumerate(rows):
                        original=baseline[i]
                        self.assertEqual((original.id,original.name,original.followup),
                                         (row.id,row.name,row.followup))
                        affected="ChainedControl" if i%2==0 else "DirectBind"
                        self.assertEqual((0,0),self.fact(row,affected))
                        index=self.uc["Pull"+affected]
                        self.assertEqual(original.values[:index]+original.values[index+1:],
                                         row.values[:index]+row.values[index+1:])
                        expected=list(original.status)
                        expected[index]=0
                        # An opaque new primary effect cannot establish the
                        # absence of pull on the control row. This is the
                        # existing FindPullDeclaration contract, not loss of
                        # the opener\'s positive pull or installed link.
                        if i%2==1 and label in ("derived_bound","derived_sustain",
                                                "other_class_same_bound_identity"):
                            expected[self.uc["PullEffect"]]=0
                            expected[self.uc["PullChainedControl"]]=0
                        self.assertEqual(expected,list(row.status))
        control.GetMyTemplate.return_value=bind_template()
        renamed_control.GetMyTemplate.return_value=bind_template("RenamedControl")
        self.assertEqual(baseline,self.read()[1])

    def test_carry_identity_and_visibility_metadata(self):
        """Carrier exclusion is not carried-unit exclusion; Squadsight is a mode."""
        mask=self.uc["PullEffectExclusionMask"]
        self.assertEqual(256,mask(exclusions("CarryUnit")))
        self.assertEqual(0,mask(exclusions("BeingCarried")))
        self.assertEqual(256,mask(exclusions("CarryUnit","BeingCarried")))
        vis=self.uc["PullVisibilityMask"]
        self.assertEqual(32,vis(visibility(bRequireGameplayVisible=False,bAllowSquadsight=True)))
        self.assertEqual(32,vis(visibility(bRequireGameplayVisible=False,bActAsSquadsight=True)))
        self.assertEqual(33,vis(visibility(bAllowSquadsight=True,bActAsSquadsight=True)))
        for flag in ('bVisibleToAnyAlly','bExcludeGameplayVisible','bDisablePeeksOnMovement',
                     'bNoEnemyViewers','bRequireMatchCoverType'):
            self.assertEqual(65,vis(visibility(**{flag:True})))
        self.assertEqual(65,vis(visibility(RequireGameplayVisibleTags=UCArray(['Concealment']))))
        opener=self.install(101,pull_template(conditions=[
            exclusions("BeingCarried"),visibility(bAllowSquadsight=True)]))
        self.assertEqual((0,1),self.fact(self.read()[1][0],"TargetFlags"))
        self.assertEqual((33,1),self.fact(self.read()[1][0],"VisibilityFlags"))
        opener.GetMyTemplate.return_value=pull_template(conditions=[
            exclusions("CarryUnit"),visibility(bActAsSquadsight=True)])
        self.assertEqual((256,1),self.fact(self.read()[1][0],"TargetFlags"))
        self.assertEqual((33,1),self.fact(self.read()[1][0],"VisibilityFlags"))

    def test_target_condition_bound_distinguishes_partial_count_from_unknown(self):
        """Within-bound count covers visited entries; oversized whole list is unknown."""
        conditions=[properties(288,1152),visibility(),None,
                    effect("CustomCondition"),exclusions(*(["Other"]*33))]
        opener=self.install(101,pull_template(conditions=conditions))
        row=self.read()[1][0]
        self.assertEqual((3,1),self.fact(row,"TargetUnmodeled"))
        # A null may conceal a UnitProperty restriction; range is unknown.
        self.assertEqual((0,0),self.fact(row,"MinRange"))
        self.assertEqual((0,0),self.fact(row,"MaxRange"))
        self.assertEqual((3087,1),self.fact(row,"TargetFlags"))
        self.assertEqual((1,1),self.fact(row,"VisibilityFlags"))
        opener.GetMyTemplate.return_value=pull_template(conditions=[c for c in conditions if c is not None])
        row=self.read()[1][0]
        self.assertEqual((2,1),self.fact(row,"TargetUnmodeled"))
        self.assertEqual((288,1),self.fact(row,"MinRange"))
        self.assertEqual((1152,1),self.fact(row,"MaxRange"))
        opener.GetMyTemplate.return_value=pull_template(conditions=[visibility()]*32)
        self.assertEqual((0,1),self.fact(self.read()[1][0],"TargetUnmodeled"))
        opener.GetMyTemplate.return_value=pull_template(conditions=[visibility()]*33)
        row=self.read()[1][0]
        for field in ("MinRange","MaxRange","TargetFlags","VisibilityFlags","TargetUnmodeled"):
            self.assertEqual((0,0),self.fact(row,field))
        self.assertEqual((1,1),self.fact(row,"Effect"))

    def test_installed_link_resolution(self):
        """Unique current same-owner template only; ambiguity and missing rows differ."""
        resolve = self.uc["FindInstalledPullFollowup"]
        control = "Renamed"
        self.assertEqual(1,resolve(UCArray(["Pull",control]),"Renamed"))
        self.assertEqual(-2,resolve(UCArray([control]),"Other"))
        self.assertEqual(-3,resolve(UCArray([control,control]),"Renamed"))
        self.assertEqual(-1,resolve(UCArray([control,""]),"Renamed"))
        self.assertEqual(-1,resolve(UCArray([control]),""))
        self.assertEqual(-1,resolve(UCArray([control]*129),"Renamed"))

    def test_range_intersections_and_partial_masks(self):
        """Actual world-unit properties intersect; a subclass/invalid range is unknown."""
        declared = self.uc["DeclaredPullRange"]
        conditions = UCArray([properties(288,1152),properties(384,960),visibility()])
        self.assertEqual(384,declared(conditions,True))
        self.assertEqual(960,declared(conditions,False))
        self.assertEqual(-2,declared(UCArray([visibility()]),True))
        self.assertEqual(-1,declared(UCArray([None]),False))
        self.assertEqual(-1,declared(UCArray([properties(maximum=-1)]),False))
        self.assertEqual(-1,declared(UCArray([properties(maximum=float("nan"))]),False))
        self.assertEqual(-1,declared(UCArray([effect("CustomRange","X2Condition_UnitProperty")]),False))
        self.assertEqual(-1,declared(UCArray([visibility()]*33),False))
        self.assertEqual(3199,self.uc["PullPropertyMask"](properties(
            ExcludeLargeUnits=True,ExcludeCivilian=True,ExcludeImpaired=True)))
        self.assertEqual(63,self.uc["PullVisibilityMask"](visibility(
            bRequireLOS=True,bRequireBasicVisibility=True,bCannotPeek=True,
            bRequireNotMatchCoverType=True,bAllowSquadsight=True)))
        self.assertEqual(896,self.uc["PullEffectExclusionMask"](exclusions("Bind","CarryUnit","VoidConduit","Other")))
        self.assertEqual(-1,self.uc["PullEffectExclusionMask"](exclusions(*(["Other"]*33))))
        self.install(101,pull_template(conditions=[properties(1200,900),
                    visibility(),effect("CustomCondition"),exclusions(*(["Other"]*33))]))
        row=self.read()[1][0]
        self.assertEqual((0,0),self.fact(row,"MinRange"))
        self.assertEqual((0,0),self.fact(row,"MaxRange"))
        self.assertEqual((3087,1),self.fact(row,"TargetFlags"))
        self.assertEqual((1,1),self.fact(row,"VisibilityFlags"))
        self.assertEqual((2,1),self.fact(row,"TargetUnmodeled"))

    def test_normal_entry_installed_stock_and_renamed_chain(self):
        """Same loaded properties and explicit link, independent of ability/unit names."""
        self.install(101,pull_template())
        self.install(102,bind_template())
        self.install(103,pull_template("RenamedPull","RenamedControl"))
        self.install(104,bind_template("RenamedControl"))
        self.fixture.enemy.GetMyTemplate.return_value.Name="RenamedEnemy"
        ok,rows=self.read()
        self.assertTrue(ok)
        for index, name, link in ((0,"Bind",102),(2,"RenamedControl",104)):
            row=rows[index]
            self.assertEqual((name,link),(row.name,row.followup))
            self.assertEqual([1,0,1,1,1,0,288,1152,3983,1,1,0,1,0,0,1,1],row.values)
            self.assertEqual([1,1,1,1,1,2,1,1,1,1,1,1,1,1,1,1,1],row.status)
        for row in (rows[1],rows[3]):
            self.assertEqual((1,1),self.fact(row,"DirectBind"))
            self.assertEqual((0,2),self.fact(row,"Effect"))
            self.assertEqual((96,1),self.fact(row,"MaxRange"))
            self.assertEqual((0,2),self.fact(row,"MinRange"))
            self.assertEqual((25,1),self.fact(row,"VisibilityFlags"))
            self.assertEqual((0,2),self.fact(row,"Neighbor"))

    def test_same_name_changed_mechanism_and_missing_chain(self):
        """Replace actual templates without renaming them; never infer AdditionalAbilities."""
        opener=self.install(101,pull_template())
        follow=self.install(102,bind_template())
        self.assertEqual((1,1),self.fact(self.read()[1][0],"ChainedControl"))
        follow.GetMyTemplate.return_value=template("Bind",target=[effect("X2Effect_ApplyWeaponDamage")])
        self.assertEqual((0,2),self.fact(self.read()[1][0],"ChainedControl"))
        follow.GetMyTemplate.return_value=template("Bind",target=[effect("UnknownModEffect")])
        self.assertEqual((0,0),self.fact(self.read()[1][0],"ChainedControl"))
        opener.GetMyTemplate.return_value=pull_template(followup=None)
        opener.GetMyTemplate.return_value.AdditionalAbilities=UCArray(["Bind"])
        row=self.read()[1][0]
        self.assertEqual((1,1),self.fact(row,"Effect"))
        self.assertEqual((0,2),self.fact(row,"Immediate"))
        self.assertEqual((0,2),self.fact(row,"ChainedControl"))
        opener.GetMyTemplate.return_value=template("GetOverHere",target=[effect("X2Effect_ApplyWeaponDamage")])
        self.assertEqual((0,2),self.fact(self.read()[1][0],"Effect"))
        opener.GetMyTemplate.return_value=template("GetOverHere",target=[effect("UnknownModEffect")])
        self.assertEqual((0,0),self.fact(self.read()[1][0],"Effect"))

    def test_modes_neighbors_and_hit_properties(self):
        """Unsupported activation modes, hit gates and derived conditions stay explicit."""
        self.install(101,pull_template(target=[pull_effect(RequireVisibleTile=True),
            immediate(ActivateAbilityOnTarget=True)],shooter_conditions=[neighbor(True)]))
        self.install(102,bind_template())
        row=self.read()[1][0]
        self.assertEqual(("Bind",0),(row.name,row.followup))
        self.assertEqual((1,1),self.fact(row,"VisibleLanding"))
        self.assertEqual((1,1),self.fact(row,"NeighborVisible"))
        self.assertEqual((0,0),self.fact(row,"Immediate"))
        self.assertEqual((0,0),self.fact(row,"ChainedControl"))
        tpl=self.fixture.history.objects[101].GetMyTemplate.return_value
        tpl.AbilityTargetEffects=UCArray([pull_effect(),immediate(EffectTargetOnly=False)])
        self.assertEqual((0,0),self.fact(self.read()[1][0],"Immediate"))
        tpl.AbilityTargetEffects=UCArray([pull_effect(),immediate(EffectAddedFn=None)])
        self.assertEqual((0,0),self.fact(self.read()[1][0],"Immediate"))
        tpl.AbilityTargetEffects=UCArray([pull_effect(bApplyOnHit=False),immediate()])
        row=self.read()[1][0]
        self.assertEqual((0,1),self.fact(row,"OnHit"))
        self.assertEqual((1,1),self.fact(row,"InstalledFollowup"))
        self.assertEqual((0,0),self.fact(row,"ChainedControl"))
        tpl.AbilityTargetEffects=UCArray([pull_effect(),immediate(bApplyOnHit=False)])
        row=self.read()[1][0]
        self.assertEqual((0,1),self.fact(row,"ImmediateOnHit"))
        self.assertEqual((0,0),self.fact(row,"ChainedControl"))
        tpl.AbilityShooterConditions=UCArray([effect("CustomNeighbor","X2Condition_UnblockedNeighborTile")])
        self.assertEqual((0,0),self.fact(self.read()[1][0],"Neighbor"))
        tpl.AbilityShooterConditions=UCArray([neighbor(False),None])
        row=self.read()[1][0]
        self.assertEqual((1,1),self.fact(row,"Neighbor"))
        self.assertEqual((0,0),self.fact(row,"NeighborVisible"))
        tpl.AbilityTargetStyle=effect("X2AbilityTarget_Single",OnlyIncludeTargetsInsideWeaponRange=True)
        self.assertEqual((1,1),self.fact(self.read()[1][0],"WeaponRangeGate"))
        tpl.AbilityTargetStyle=effect("CustomTarget","X2AbilityTarget_Single")
        self.assertEqual((0,0),self.fact(self.read()[1][0],"SingleTarget"))

    def test_primary_scope_and_bounded_condition_lists(self):
        """Other effect scopes and oversized lists cannot manufacture a primary chain."""
        opener=self.install(101,pull_template(target=[],shooter=[pull_effect(),immediate()]))
        self.install(102,bind_template())
        row=self.read()[1][0]
        self.assertEqual((0,2),self.fact(row,"Effect"))
        opener.GetMyTemplate.return_value=pull_template(target=[pull_effect()],
                                                        multi=[immediate()])
        row=self.read()[1][0]
        self.assertEqual((1,1),self.fact(row,"Effect"))
        self.assertEqual((0,0),self.fact(row,"ChainedControl"))
        opener.GetMyTemplate.return_value=pull_template(target=[],multi=[pull_effect(),immediate()])
        self.assertEqual((0,0),self.fact(self.read()[1][0],"Effect"))
        opener.GetMyTemplate.return_value=pull_template(target=[pull_effect(),effect("Unknown")])
        self.assertEqual((0,0),self.fact(self.read()[1][0],"Immediate"))
        opener.GetMyTemplate.return_value=pull_template(conditions=[properties()]*33,
                                                        shooter_conditions=[neighbor()]*33)
        row=self.read()[1][0]
        self.assertEqual((0,0),self.fact(row,"MinRange"))
        self.assertEqual((0,0),self.fact(row,"TargetFlags"))
        self.assertEqual((0,0),self.fact(row,"Neighbor"))
        self.assertEqual((1,1),self.fact(row,"ChainedControl"))

    def test_uninstalled_duplicate_and_unverified_owners(self):
        """Global names or another unit's ability do not resolve a same-owner link."""
        self.install(101,pull_template())
        self.install(202,bind_template(),unit=self.fixture.other)
        row=self.read()[1][0]
        self.assertEqual(("Bind",0),(row.name,row.followup))
        self.assertEqual((0,2),self.fact(row,"InstalledFollowup"))
        follow=self.install(102,bind_template())
        self.assertEqual((1,1),self.fact(self.read()[1][0],"ChainedControl"))
        follow.GetMyTemplateName.return_value="WrongStoredName"
        self.assertEqual((0,0),self.fact(self.read()[1][0],"InstalledFollowup"))
        follow.GetMyTemplateName.return_value="Bind"
        duplicate=self.install(103,bind_template())
        self.assertEqual((0,0),self.fact(self.read()[1][0],"InstalledFollowup"))
        duplicate.OwnerStateObject.ObjectID=99
        self.assertEqual((0,0),self.fact(self.read()[1][0],"InstalledFollowup"))
        self.fixture.enemy.Abilities.pop()
        follow.bRemoved=True
        self.assertEqual((0,0),self.fact(self.read()[1][0],"InstalledFollowup"))

    def test_current_snapshot_and_output_reset(self):
        """Stale/unauthorized/changed history and duplicate IDs clear all output arrays."""
        self.install(101,pull_template())
        follow=self.install(102,bind_template())
        self.assertTrue(self.read()[0])
        arrays=[UCArray([99,98]) for _ in range(6)]
        self.assertEqual((False,[]),self.read(index=41,arrays=arrays))
        self.assertEqual([[]]*6,arrays)
        self.fixture.allowed=[]
        self.assertEqual((False,[]),self.read(arrays=arrays))
        self.fixture.allowed=[21,99]
        self.fixture.enemy.Abilities.append(NS(ObjectID=101))
        self.assertEqual((False,[]),self.read(arrays=arrays))
        self.fixture.enemy.Abilities.pop()
        tpl=follow.GetMyTemplate.return_value
        def change():
            """Simulate a history change while reading a loaded template."""
            self.fixture.history.index+=1
            return tpl
        follow.GetMyTemplate.side_effect=change
        self.assertEqual((False,[]),self.read(arrays=arrays))
        self.assertEqual([[]]*6,arrays)

    def test_read_only_contract(self):
        """Only Aid may consume the facts. Both reader and consumer must be observational."""
        source=SOURCE.read_text(encoding="utf-8-sig")
        new=source[source.index("private static function bool KnownOtherPullEffect"):]
        consumer = SOURCE.parent / "APX_AidExposure.uc"
        view = consumer.read_text(encoding="utf-8-sig")
        self.assertIn("ReadUnitPullFacts(", function_body(view, "AddEnemy"))
        self.assertEqual(1, new.count(".FindAbility("))
        self.assertIn("Subject.FindAbility(Required)",function_body(new,"ConfirmPullSlot"))
        self.assertNotIn(".FindAbility(",view)
        for token in ("CanActivateAbility(", "CanAfford(", "GetGameRulesCache",
                      "GetCurrentStat(", "NumActionPoints(", "GetHitRange(",
                      "MeetsCondition(", "FindAvailableNeighborTile(", "ModifyStateObject(",
                      "SubmitGameState(", "GetAmmo", "GetCooldown"):
            self.assertNotIn(token,new)
            self.assertNotIn(token,view)
        for token in ("FindAvailableNeighborTileWeighted(", "SetVisibilityLocation(", "GetHitChance(",
                      "SYNC_RAND", "ActionPoints.Length", "GetCurrentCharges("):
            self.assertNotIn(token,view)
        for path in SOURCE.parent.glob("*.uc"):
            if path not in (SOURCE, consumer):
                self.assertNotIn("ReadUnitPullFacts(",path.read_text(encoding="utf-8-sig"))
        self.assertIn("ReadUnitAbilities(",function_body(source,"ReadUnitPullFacts"))


if __name__=="__main__":
    unittest.main()
