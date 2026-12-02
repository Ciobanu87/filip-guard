"""Actual WooCommerce core fixtures; no live profile, store, gateway or SMTP."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import unittest
import zipfile
from run import RealWordPressTests,php_quote

SHA='8fe15ed36796eefd8aebc84363520ea10b95e034071353ba3e4773333f09f278'

class WooRepairTests(RealWordPressTests):
    def install(self,site):
        (site.wp/'wp-content/mu-plugins/fg-woo-no-mail.php').write_text("<?php add_filter('pre_wp_mail','__return_false');")
        target=site.wp/'wp-content/plugins/woocommerce'
        if not target.exists():
            artifact=Path(os.environ['FG_WOO_ARCHIVE'])
            if artifact.stat().st_size!=16848204 or hashlib.sha256(artifact.read_bytes()).hexdigest()!=SHA:
                raise ValueError('Pinned official WooCommerce artifact required')
            with zipfile.ZipFile(artifact) as archive:
                for info in archive.infolist():
                    path=Path(info.filename)
                    if (path.is_absolute() or '..' in path.parts or path.parts[0]!='woocommerce'
                            or (info.external_attr>>16)&0o170000==0o120000):raise ValueError('Regular plugin paths only')
                archive.extractall(target.parent)
            site.wpcli('plugin','activate','woocommerce')
            site.wpcli('eval',"WC_Install::install();update_option('woocommerce_allow_tracking','no');update_option('woocommerce_enable_coupons','yes');")
        self.assertEqual(site.wpcli('eval','echo WC_VERSION;'),'11.3.1')

    def case(self,old,new,probe,*,fail=False,setup=''):
        def prepare(site):
            self.install(site)
            # Authoritative real WooCommerce orders, distinct from generic
            # transaction tables. No payment gateway or order emails are used.
            site.wpcli('eval',"add_filter('pre_wp_mail','__return_false');$o=wc_create_order();$o->set_status('pending');$o->set_total(17);$o->save();update_option('fg_woo_protected_order',$o->get_id());"+setup)
            site.fg_woo_order=site.wpcli('option','get','fg_woo_protected_order')
        def after_backup(site):
            site.fg_woo_new_order=site.wpcli('eval',"add_filter('pre_wp_mail','__return_false');$o=wc_create_order();$o->set_status('pending');$o->set_total(23);$o->save();echo $o->get_id();")
        def retained(site):
            ids=[site.fg_woo_order]+([site.fg_woo_new_order] if hasattr(site,'fg_woo_new_order') else [])
            totals=[17]+([23] if len(ids)>1 else [])
            for id,total in zip(ids,totals):
                value=site.wpcli('eval',"$o=wc_get_order("+str(int(id))+");echo $o?json_encode(array($o->get_status(),(int)$o->get_total())):'null';")
                self.assertEqual(json.loads(value),['pending',total])
        def check(site):
            retained(site)
            return probe(site) if callable(probe) else site.wpcli('eval',probe)=='verified'
        def rollback(site):
            retained(site);return not check(site)
        self.common_plugin_repair('<?php '+old,'<?php '+new,check,prepare_site=prepare,
            after_backup=after_backup,rollback_check=rollback,probe_before_forced_rollback=True,force_rollback=fail)

    def country_case(self,fail=False):
        prefix="add_filter('woocommerce_countries_shipping_countries',function($countries){"
        old=prefix+"unset($countries['FR']);return $countries;});"
        new=prefix+"return $countries;});"
        probe=" $c=WC()->countries->get_shipping_countries();echo isset($c['FR'],$c['RO'])&&!isset($c['XX'])?'verified':'failed';"
        self.case(old,new,probe,fail=fail,setup="update_option('woocommerce_ship_to_countries','specific');update_option('woocommerce_specific_ship_to_countries',array('FR','RO'));")
    def test_woo001_shipping_country_repair(self):self.country_case()
    def test_woo001_source_rollback_preserves_new_orders(self):self.country_case(True)

    def currency_case(self,fail=False):
        old="add_filter('woocommerce_currency',function($currency){return 'USD';});"
        new="add_filter('woocommerce_currency',function($currency){return $currency;});"
        probe="echo get_woocommerce_currency()==='RON'&&get_woocommerce_currency_symbol()==='lei'&&strpos(wc_price(12.5),'lei')!==false?'verified':'failed';"
        self.case(old,new,probe,fail=fail,setup="update_option('woocommerce_currency','RON');")
    def test_woo011_currency_repair_uses_store_currency(self):self.currency_case()
    def test_woo011_source_rollback_preserves_new_orders(self):self.currency_case(True)

    def sku_case(self,fail=False):
        old="function fg_import_id($sku){return (int)$sku;}"
        new="function fg_import_id($sku){return wc_get_product_id_by_sku((string)$sku);}"
        setup="$p=new WC_Product_Simple();$p->set_name('Synthetic SKU fixture');$p->set_regular_price('10');$p->set_sku('SKU-'.wp_generate_uuid4());$p->save();update_option('fg_woo_product_id',$p->get_id());update_option('fg_woo_product_sku',$p->get_sku());"
        probe="$id=(int)get_option('fg_woo_product_id');$sku=get_option('fg_woo_product_sku');echo fg_import_id($sku)===$id&&fg_import_id('unregistered-synthetic-sku')===0&&wc_get_product($id)->get_sku()===$sku?'verified':'failed';"
        self.case(old,new,probe,fail=fail,setup=setup)
    def test_woo012_import_resolves_actual_product_sku(self):self.sku_case()
    def test_woo012_source_rollback_preserves_product_and_new_orders(self):self.sku_case(True)

    def variation_case(self,fail=False):
        old="function fg_available_price($id){return (float)wc_get_product($id)->get_variation_price('min',true);}"
        new="function fg_available_price($id){$prices=array();foreach(wc_get_product($id)->get_children() as $child){$v=wc_get_product($child);if($v&&$v->is_in_stock()&&$v->is_purchasable()){$prices[]=(float)wc_get_price_to_display($v);}}return $prices?min($prices):null;}"
        setup="update_option('woocommerce_hide_out_of_stock_items','no');$p=new WC_Product_Variable();$p->set_name('Synthetic variable product');$p->save();$attr=new WC_Product_Attribute();$attr->set_name('lab_size');$attr->set_options(array('a','b'));$attr->set_variation(true);$p->set_attributes(array($attr));$p->save();foreach(array(array('a','1',0),array('b','10',5)) as $row){$v=new WC_Product_Variation();$v->set_parent_id($p->get_id());$v->set_attributes(array('lab_size'=>$row[0]));$v->set_regular_price($row[1]);$v->set_manage_stock(true);$v->set_stock_quantity($row[2]);$v->set_status('publish');$v->save();}WC_Product_Variable::sync($p->get_id());update_option('fg_woo_variable_id',$p->get_id());"
        probe="$id=(int)get_option('fg_woo_variable_id');$p=wc_get_product($id);$stocks=array();foreach($p->get_children() as $child){$stocks[]=(int)wc_get_product($child)->get_stock_quantity();}sort($stocks);echo fg_available_price($id)===10.0&&$stocks===array(0,5)?'verified':'failed';"
        self.case(old,new,probe,fail=fail,setup=setup)
    def test_woo009_unavailable_variation_does_not_set_display_price(self):self.variation_case()
    def test_woo009_source_rollback_preserves_stock_and_new_orders(self):self.variation_case(True)

    def private_order_case(self,fail=False):
        prefix="add_action('rest_api_init',function(){register_rest_route('fg-woo/v1','/private-order',array('methods'=>'GET','permission_callback'=>"
        suffix=",'callback'=>function(){return array('id'=>(int)get_option('fg_woo_protected_order'),'total'=>wc_get_order((int)get_option('fg_woo_protected_order'))->get_total());}));});"
        old=prefix+"'__return_true'"+suffix
        new=prefix+"function(){return current_user_can('manage_woocommerce');}"+suffix
        probe="do_action('rest_api_init');wp_set_current_user(0);$a=rest_do_request(new WP_REST_Request('GET','/fg-woo/v1/private-order'));$u=get_user_by('login','fg-subscriber');wp_set_current_user($u->ID);$b=rest_do_request(new WP_REST_Request('GET','/fg-woo/v1/private-order'));$u=get_user_by('login','fg-admin');wp_set_current_user($u->ID);$c=rest_do_request(new WP_REST_Request('GET','/fg-woo/v1/private-order'));$d=$c->get_data();echo $a->get_status()>=400&&$b->get_status()>=400&&$c->get_status()===200&&$d['id']==(int)get_option('fg_woo_protected_order')?'verified':'failed';"
        self.case(old,new,probe,fail=fail)
    def test_woo014_private_order_route_rejects_anonymous_and_subscriber(self):self.private_order_case()
    def test_woo014_source_rollback_preserves_private_order_data(self):self.private_order_case(True)

    def company_case(self,fail=False):
        prefix="add_filter('woocommerce_checkout_fields',function($fields){"
        old=prefix+"unset($fields['billing']['billing_company']);return $fields;});"
        new=prefix+"$fields['billing']['billing_company']['required']=true;return $fields;});"
        probe="$c=WC_Checkout::instance();$m=new ReflectionMethod($c,'validate_posted_data');$m->setAccessible(true);$data=array('billing_company'=>'','billing_country'=>'RO','ship_to_different_address'=>0);$e=new WP_Error();$args=array(&$data,&$e);$m->invokeArgs($c,$args);$missing=in_array('billing_company_required',$e->get_error_codes(),true);$data['billing_company']='Synthetic Company';$e=new WP_Error();$args=array(&$data,&$e);$m->invokeArgs($c,$args);echo $missing&&!in_array('billing_company_required',$e->get_error_codes(),true)?'verified':'failed';"
        self.case(old,new,probe,fail=fail)
    def test_woo010_company_field_uses_actual_checkout_validation(self):self.company_case()
    def test_woo010_source_rollback_preserves_new_orders(self):self.company_case(True)

    def zone_case(self,fail=False):
        old="function fg_zone($package){$z=WC_Shipping_Zones::get_zones();usort($z,function($a,$b){return $b['zone_order']<=>$a['zone_order'];});return (int)$z[0]['zone_id'];}"
        new="function fg_zone($package){return (int)WC_Shipping_Zones::get_zone_matching_package($package)->get_id();}"
        setup="foreach(WC_Shipping_Zones::get_zones() as $row){(new WC_Shipping_Zone($row['zone_id']))->delete();}$a=new WC_Shipping_Zone();$a->set_zone_name('FG specific');$a->set_zone_order(0);$a->add_location('RO','country');$a->add_location('010*','postcode');$a->save();$b=new WC_Shipping_Zone();$b->set_zone_name('FG general');$b->set_zone_order(10);$b->add_location('RO','country');$b->save();update_option('fg_specific_zone',$a->get_id());update_option('fg_general_zone',$b->get_id());"
        probe="$p=array('destination'=>array('country'=>'RO','state'=>'','postcode'=>'010101'));$a=fg_zone($p);$p['destination']['postcode']='990000';$b=fg_zone($p);echo $a==get_option('fg_specific_zone')&&$b==get_option('fg_general_zone')?'verified':'failed';"
        self.case(old,new,probe,fail=fail,setup=setup)
    def test_woo002_shipping_priority_uses_actual_zone_matcher(self):self.zone_case()
    def test_woo002_source_rollback_preserves_new_orders(self):self.zone_case(True)

    def coupon_case(self,fail=False):
        prefix="function fg_discount($order,$codes){$d=new WC_Discounts(wc_get_order($order));foreach("
        suffix=" as $code){$d->apply_coupon(new WC_Coupon($code));}return (float)array_sum($d->get_discounts_by_coupon());}"
        old=prefix+'$codes'+suffix;new=prefix+'array_unique($codes)'+suffix
        setup="update_option('woocommerce_calc_discounts_sequentially','yes');$p=new WC_Product_Simple();$p->set_name('FG coupon product');$p->set_regular_price('100');$p->save();$o=wc_create_order();$o->add_product($p,1);$o->calculate_totals(false);$o->save();$c=new WC_Coupon();$c->set_code('fg-'.wp_generate_uuid4());$c->set_discount_type('percent');$c->set_amount(10);$c->save();update_option('fg_discount_order',$o->get_id());update_option('fg_discount_code',$c->get_code());"
        probe="$id=(int)get_option('fg_discount_order');$c=get_option('fg_discount_code');echo abs(fg_discount($id,array($c,$c))-10)<0.001&&fg_discount($id,array())===0.0&&abs(fg_discount($id,array($c))-10)<0.001?'verified':'failed';"
        self.case(old,new,probe,fail=fail,setup=setup)
    def test_woo003_coupon_list_deduplicates_before_actual_discounts(self):self.coupon_case()
    def test_woo003_source_rollback_preserves_new_orders(self):self.coupon_case(True)

    def tax_case(self,fail=False):
        prefix="function fg_tax($lines,$rates){$total=0;foreach($lines as $line){$tax=array_sum(WC_Tax::calc_tax($line,$rates,false));$total+="
        old=prefix+"wc_round_tax_total($tax);}return $total;}"
        new=prefix+"$tax;}return wc_round_tax_total($total);}"
        probe="$rates=array(1=>array('rate'=>'20','label'=>'Synthetic','shipping'=>'yes','compound'=>'no'));$lines=array(0.03,0.03,0.03);$raw=0;foreach($lines as $line){$raw+=array_sum(WC_Tax::calc_tax($line,$rates,false));}$order_total=wc_round_tax_total($raw);echo abs($order_total-0.02)<0.0001&&abs(fg_tax($lines,$rates)-$order_total)<0.0001&&fg_tax(array(),$rates)==0?'verified':'failed';"
        self.case(old,new,probe,fail=fail,setup="update_option('woocommerce_tax_round_at_subtotal','yes');update_option('woocommerce_price_num_decimals','2');")
    def test_woo004_tax_rounds_actual_core_amounts_at_subtotal(self):self.tax_case()
    def test_woo004_source_rollback_preserves_new_orders(self):self.tax_case(True)

    def signature_case(self,fail=False):
        prefix="function fg_signature($raw,$signature,$secret){return hash_equals(base64_encode(hash_hmac('sha256',"
        suffix=",wp_specialchars_decode($secret,ENT_QUOTES),true)),$signature);}"
        old=prefix+'wp_json_encode(json_decode($raw,true))'+suffix
        new=prefix+'$raw'+suffix
        probe="$w=new WC_Webhook();$w->set_secret('synthetic-key-only');$raw=\"{ \\\"event\\\" : \\\"paid\\\", \\\"id\\\": 7 }\";$sig=$w->generate_signature($raw);echo fg_signature($raw,$sig,$w->get_secret())&&!fg_signature($raw.' ',$sig,$w->get_secret())&&!fg_signature($raw,$sig,'wrong-secret')?'verified':'failed';"
        self.case(old,new,probe,fail=fail)
    def test_woo006_signature_uses_actual_WooCommerce_raw_payload(self):self.signature_case()
    def test_woo006_source_rollback_preserves_new_orders(self):self.signature_case(True)

    def archive_case(self,fail=False):
        prefix="function fg_variation_ids($parent){return wc_get_products(array('type'=>'variation','parent'=>$parent,'return'=>'ids','orderby'=>'ID','order'=>'ASC','limit'=>"
        old=prefix+"-1));}";new=prefix+"5));}"
        setup="$p=new WC_Product_Variable();$p->set_name('FG bounded archive');$p->save();for($i=0;$i<12;$i++){$v=new WC_Product_Variation();$v->set_parent_id($p->get_id());$v->set_regular_price('10');$v->set_status('publish');$v->save();}update_option('fg_archive_parent',$p->get_id());"
        probe="$GLOBALS['fg_observed_queries']=array();add_filter('posts_request',function($sql){if(strpos($sql,'product_variation')!==false){$GLOBALS['fg_observed_queries'][]=$sql;}return $sql;});$ids=fg_variation_ids((int)get_option('fg_archive_parent'));$bounded=count($ids)===5&&count($GLOBALS['fg_observed_queries'])>0;foreach($GLOBALS['fg_observed_queries'] as $sql){if(!preg_match('/LIMIT\\s+0,\\s*5/i',$sql)){$bounded=false;}}echo $bounded?'verified':'failed';"
        self.case(old,new,probe,fail=fail,setup=setup)
    def test_woo013_actual_variation_query_has_SQL_limit(self):self.archive_case()
    def test_woo013_source_rollback_preserves_new_orders(self):self.archive_case(True)

    def reservation_case(self,fail=False):
        old="function fg_reserve($id){$o=wc_get_order($id);foreach($o->get_items() as $item){if($item->get_product()->get_stock_quantity()<$item->get_quantity()){return false;}}return true;}"
        new="function fg_reserve($id){try{wc_reserve_stock_for_order(wc_get_order($id));return true;}catch(Exception $e){return false;}}"
        def probe(site):
            from concurrent.futures import ThreadPoolExecutor
            fixture=site.wpcli('eval',"add_filter('pre_wp_mail','__return_false');update_option('woocommerce_manage_stock','yes');update_option('woocommerce_hold_stock_minutes','60');$p=new WC_Product_Simple();$p->set_name('FG final unit');$p->set_regular_price('10');$p->set_manage_stock(true);$p->set_stock_quantity(1);$p->save();$ids=array();for($i=0;$i<2;$i++){$o=wc_create_order();$o->set_status('pending');$o->add_product($p,1);$o->save();$ids[]=$o->get_id();}echo json_encode(array('product'=>$p->get_id(),'orders'=>$ids));")
            fixture=json.loads(fixture)
            with ThreadPoolExecutor(2) as pool:
                futures=[pool.submit(site.wpcli,'eval','echo fg_reserve('+str(id)+')?"accepted":"held";') for id in fixture['orders']]
                outcomes=[f.result(timeout=65) for f in futures]
            held=site.wpcli('eval','echo wc_get_held_stock_quantity(wc_get_product('+str(fixture['product'])+'));')
            return outcomes.count('accepted')==1 and outcomes.count('held')==1 and int(held)==1
        self.case(old,new,probe,fail=fail)
    def test_woo007_actual_concurrent_stock_reservations_cannot_oversell(self):self.reservation_case()
    def test_woo007_source_rollback_preserves_new_orders(self):self.reservation_case(True)


    def test_woo005_existing_core_stock_reduction_is_already_idempotent_not_fulfillment_proof(self):
        self.install(self.fixture)
        result=self.fixture.wpcli('eval',"update_option('woocommerce_manage_stock','yes');$p=new WC_Product_Simple();$p->set_name('FG idempotency diagnosis');$p->set_regular_price('10');$p->set_manage_stock(true);$p->set_stock_quantity(2);$p->save();$o=wc_create_order();$o->add_product($p,1);$o->save();wc_maybe_reduce_stock_levels($o->get_id());wc_maybe_reduce_stock_levels($o->get_id());$fresh=wc_get_product($p->get_id());echo (int)$fresh->get_stock_quantity()===1?'verified':'failed';")
        self.assertEqual(result,'verified')
    def test_woo008_existing_core_expired_hold_is_not_a_stock_block_not_repair_proof(self):
        self.install(self.fixture)
        result=self.fixture.wpcli('eval',"update_option('woocommerce_manage_stock','yes');update_option('woocommerce_hold_stock_minutes','60');$p=new WC_Product_Simple();$p->set_name('FG expiry diagnosis');$p->set_regular_price('10');$p->set_manage_stock(true);$p->set_stock_quantity(1);$p->save();$o=wc_create_order();$o->add_product($p,1);$o->save();wc_reserve_stock_for_order($o);$before=wc_get_held_stock_quantity($p);global $wpdb;$wpdb->update($wpdb->wc_reserved_stock,array('expires'=>'2001-01-01 00:00:00'),array('order_id'=>$o->get_id()));$after=wc_get_held_stock_quantity($p);$new=wc_create_order();$new->add_product($p,1);$new->save();wc_reserve_stock_for_order($new);echo (int)$before===1&&(int)$after===0&&(int)wc_get_held_stock_quantity($p)===1?'verified':'failed';")
        self.assertEqual(result,'verified')

    def test_woo_live_profile_is_still_held_with_actual_plugin_active(self):
        self.install(self.fixture)
        owner=self.fixture.gateway(owner=True)
        _,inventory=owner._request('/wp-json/filip-guard/v1/resources/post/'+str(self.post_id)+'/compatibility')
        evidence=inventory['evidence']
        self.assertIn('woocommerce',json.dumps(evidence).lower())
        result=owner.assess_compatibility(self.fixture.site_url,'post',self.post_id,self.fixture.admin_id,
            reviewed_theme_sha256=evidence['theme_sha256'])
        self.assertFalse(result['production_write_authorized'])
        self.assertFalse(result['live_compatibility_proven'])

if __name__=='__main__':
    selected=os.environ.get('FG_WOO_CASES','').split(',')
    names=[name for name in dir(WooRepairTests) if name.startswith('test_woo') and (selected==[''] or any(name.startswith('test_'+case+'_') for case in selected))]
    result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(WooRepairTests(n) for n in names))
    print(json.dumps({'status':'actual-woocommerce-fixtures-passed' if result.wasSuccessful() else 'actual-woocommerce-fixtures-failed',
        'diagnostic_only_case_ids':['WOO-005','WOO-008'],'repair_case_ids':['WOO-001','WOO-002','WOO-003','WOO-004','WOO-006','WOO-007','WOO-009','WOO-010','WOO-011','WOO-012','WOO-013','WOO-014'],
        'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'woocommerce':'11.3.1',
        'production_profile_unchanged':True,'real_gateway_calls':0,'real_ai_calls':0,'external_smtp_messages':0}))
    raise SystemExit(0 if result.wasSuccessful() else 1)
