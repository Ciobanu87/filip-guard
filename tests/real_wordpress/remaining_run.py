"""Only new remaining cases; explicit suite never reruns prior catalogue cases."""
import json
import os
from pathlib import Path
import sys
import unittest
from woo_run import WooRepairTests
from run import php_quote

CACHE_FIXTURE=r'''<?php
// Trusted fixture-only persistent namespace over the existing MySQL instance.
// All unrelated WordPress cache groups keep the core implementation.
class FG_Persistent_Fixture_Cache extends WP_Object_Cache {
 public function get($key,$group='default',$force=false,&$found=null){
  if($group!=='fg_posts'){return parent::get($key,$group,$force,$found);}
  global $wpdb;$table=$wpdb->prefix.'fg_cache_fixture';
  $raw=$wpdb->get_var($wpdb->prepare("SELECT cache_value FROM $table WHERE cache_key=%s",(string)$key));
  $found=$raw!==null;return $found?json_decode($raw,true):false;
 }
 public function set($key,$data,$group='default',$expire=0){
  if($group!=='fg_posts'){return parent::set($key,$data,$group,$expire);}
  if(!is_string($data)||$expire!==0){return false;}
  global $wpdb;return $wpdb->replace($wpdb->prefix.'fg_cache_fixture',array('cache_key'=>(string)$key,'cache_value'=>wp_json_encode($data)),array('%s','%s'))!==false;
 }
 public function delete($key,$group='default',$deprecated=false){
  if($group!=='fg_posts'){return parent::delete($key,$group,$deprecated);}
  global $wpdb;return $wpdb->delete($wpdb->prefix.'fg_cache_fixture',array('cache_key'=>(string)$key),array('%s'))!==false;
 }
}
add_action('muplugins_loaded',function(){global $wp_object_cache;$wp_object_cache=new FG_Persistent_Fixture_Cache();wp_using_ext_object_cache(true);},-999);
'''

class RemainingRepairTests(WooRepairTests):
    def persistent_cache_case(self,fail=False):
        def prepare(site):
            self.install(site)
            site.wpcli('eval',"global $wpdb;$wpdb->query('CREATE TABLE IF NOT EXISTS '.$wpdb->prefix.'fg_cache_fixture(cache_key VARBINARY(64) PRIMARY KEY,cache_value LONGTEXT NOT NULL)');")
            path=site.wp/'wp-content/mu-plugins/fg-persistent-fixture.php'
            path.write_text(CACHE_FIXTURE);self.addCleanup(path.unlink,missing_ok=True)
        old="<?php function fg_cached_title($id){$value=wp_cache_get((string)$id,'fg_posts');if($value!==false){return $value;}$value=get_post($id)->post_title;wp_cache_set((string)$id,$value,'fg_posts');return $value;}"
        new=old+"add_action('clean_post_cache',function($id){wp_cache_delete((string)$id,'fg_posts');});"
        retained=[]
        def check(site):
            id=int(site.wpcli('post','create','--post_type=post','--post_status=publish','--post_title=FG old cached title','--post_content=<p>Retained content</p>','--porcelain'))
            # Three independent PHP processes: fill -> update -> read. Core
            # in-request cache alone cannot satisfy this persistence assertion.
            self.assertEqual(site.wpcli('eval','echo fg_cached_title('+str(id)+');'),'FG old cached title')
            hit=site.wpcli('eval',"$found=false;$v=wp_cache_get('"+str(id)+"','fg_posts',false,$found);echo $found&&$v==='FG old cached title'?'persistent':'missing';")
            self.assertEqual(hit,'persistent')
            site.wpcli('post','update',str(id),'--post_title=FG legitimate newer title')
            observed=site.wpcli('eval','echo fg_cached_title('+str(id)+');')
            self.assertEqual(site.wpcli('post','get',str(id),'--field=post_content'),'<p>Retained content</p>')
            retained.append((site,id));return observed=='FG legitimate newer title'
        self.common_plugin_repair(old,new,check,prepare_site=prepare,force_rollback=fail,probe_before_forced_rollback=True)
        for site,id in retained:
            self.assertEqual(site.wpcli('post','get',str(id),'--field=post_title'),'FG legitimate newer title')
    def test_new_wp010_persistent_cache_invalidation(self):self.persistent_cache_case()
    def test_new_wp010_source_rollback_preserves_newer_posts(self):self.persistent_cache_case(True)

    def abandoned_stock_case(self,fail=False):
        old="function fg_expire_checkout($id){return false;}"
        new="function fg_expire_checkout($id){$o=wc_get_order($id);$minutes=(int)get_option('woocommerce_hold_stock_minutes',60);if(!$o||$minutes<=0||$o->get_status()!=='pending'||$o->is_paid()||$o->get_created_via()!=='checkout'||!$o->get_date_created()||$o->get_date_created()->getTimestamp()>time()-$minutes*60){return false;}$o->update_status('cancelled','Synthetic reviewed abandonment policy');return true;}"
        probe="""update_option('woocommerce_manage_stock','yes');update_option('woocommerce_hold_stock_minutes','60');$orders=array();$products=array();foreach(array('old','fresh','paid') as $kind){$p=new WC_Product_Simple();$p->set_name('FG abandonment '.$kind);$p->set_regular_price('10');$p->set_manage_stock(true);$p->set_stock_quantity(2);$p->save();$o=wc_create_order();$o->set_created_via('checkout');$o->set_date_created(time()-($kind==='fresh'?60:7200));$o->add_product($p,1);$o->save();wc_maybe_reduce_stock_levels($o->get_id());if($kind==='paid'){$o->update_status('processing');}$orders[$kind]=$o->get_id();$products[$kind]=$p->get_id();}fg_expire_checkout($orders['old']);fg_expire_checkout($orders['old']);fg_expire_checkout($orders['fresh']);fg_expire_checkout($orders['paid']);$ok=wc_get_order($orders['old'])->get_status()==='cancelled'&&(int)wc_get_product($products['old'])->get_stock_quantity()===2&&wc_get_order($orders['fresh'])->get_status()==='pending'&&wc_get_order($orders['paid'])->get_status()==='processing'&&(int)wc_get_product($products['fresh'])->get_stock_quantity()===1&&(int)wc_get_product($products['paid'])->get_stock_quantity()===1;echo $ok?'verified':'failed';"""
        self.case(old,new,probe,fail=fail)
    def test_new_woo008_abandoned_decremented_stock_recovers_once(self):self.abandoned_stock_case()
    def test_new_woo008_source_rollback_preserves_new_orders(self):self.abandoned_stock_case(True)

if __name__=='__main__':
    import io,hashlib,time
    selected=os.environ.get('FG_REMAINING_CASES','').split(',')
    names=[n for n in dir(RemainingRepairTests) if n.startswith('test_new_') and (selected==[''] or any(n.startswith('test_new_'+x+'_') for x in selected))]
    if not names:raise ValueError('Explicit nonempty new-case suite required')
    stream=io.StringIO();started=time.monotonic()
    result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.TestSuite(RemainingRepairTests(n) for n in names))
    print(stream.getvalue())
    proof={'schema':'filip-guard-new-remaining-only-proof-v1','tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'passed':result.wasSuccessful(),'test_names':names,'trace':stream.getvalue(),'seconds':round(time.monotonic()-started,3),'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'previous_83_case_tests_executed':0,'production_active':False,'real_ai_calls':0,'real_gateway_calls':0,'external_smtp_messages':0}
    destination=os.environ.get('FG_REMAINING_PROOF')
    if destination:Path(destination).write_text(json.dumps(proof,indent=2)+'\n')
    raise SystemExit(0 if result.wasSuccessful() else 1)
