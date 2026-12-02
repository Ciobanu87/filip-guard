import unittest
from test_guard_application import UnifiedFlowTests


class GuardPackageContextTests(UnifiedFlowTests):
    def test_package_factory_runs_only_after_site_ownership_validation(self):
        calls=[]
        def factory(session,site,principal,row):
            calls.append(site)
            return {'target':{'origin':row['origin']},'identity':{'actor':row['wordpress_user_id'],'session':session}}
        self.application.package_context_factory=factory
        self.assertEqual(self.application.package_context(self.a,self.site_a)['target']['origin'],self.origins[0])
        with self.assertRaises(PermissionError):self.application.package_context(self.b,self.site_a)
        self.assertEqual(calls,[self.site_a])
    def test_factory_cannot_bind_another_site_actor_or_session(self):
        for origin,actor,session in ((self.origins[1],7,self.a),(self.origins[0],8,self.a),(self.origins[0],7,self.b)):
            self.application.package_context_factory=lambda *args: {'target':{'origin':origin},'identity':{'actor':actor,'session':session}}
            with self.assertRaises(PermissionError):self.application.package_context(self.a,self.site_a)


def load_tests(loader,tests,pattern):
    return unittest.TestSuite(GuardPackageContextTests(name) for name in GuardPackageContextTests.__dict__ if name.startswith('test_'))
