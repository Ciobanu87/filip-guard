<?php
/** Test fixture MU-plugin: records real hooks and injects controlled side effects. */
foreach (array('post_updated', 'save_post', 'wp_after_insert_post') as $hook) {
    add_action($hook, function($id) use ($hook) {
        if (get_post_type($id) !== 'post') { return; }
        $events = get_option('fg_fixture_events', array());
        $events[] = array('hook' => $hook, 'id' => (int) $id);
        update_option('fg_fixture_events', $events, false);
    }, 100, 1);
}
add_action('save_post', function($id) {
    if ((int) get_option('fg_fixture_mutate_meta_post', 0) === (int) $id) {
        delete_option('fg_fixture_mutate_meta_post');
        update_post_meta($id, 'fg_fixture_side_effect', 'unapproved-hook-change');
    }
    if ((int) get_option('fg_fixture_recurse_post', 0) === (int) $id) {
        $count = (int) get_post_meta($id, 'fg_fixture_recursions', true);
        if ($count < 3) {
            update_post_meta($id, 'fg_fixture_recursions', $count + 1);
            wp_update_post(array('ID' => $id));
        }
    }
    if ((int) get_option('fg_fixture_mutate_post', 0) === (int) $id) {
        delete_option('fg_fixture_mutate_post');
        wp_update_post(array('ID' => $id, 'post_title' => 'Fixture plugin changed title'));
    }
}, 200, 1);
add_filter('query', function($sql) {
    global $wpdb;
    if (strpos($sql, "UPDATE {$wpdb->posts} SET post_content = ") === 0 && strpos($sql, 'BINARY `ID`') !== false) {
        $id = (int) get_option('fg_fixture_sql_race', 0);
        if ($id > 0) {
            delete_option('fg_fixture_sql_race');
            $wpdb->update($wpdb->posts, array('post_title' => 'Concurrent at SQL'), array('ID' => $id));
        }
    }
    return $sql;
});

// Fixture diagnostics expose no credentials and are never installed outside tests.
add_action('rest_api_init', function() {
    register_rest_route('fg-fixture/v1', '/runtime', array(
        'methods' => 'GET',
        'permission_callback' => function() { return current_user_can('edit_posts'); },
        'callback' => function() {
            return array('enabled' => defined('FILIP_GUARD_TEST_REPAIRS') && FILIP_GUARD_TEST_REPAIRS === true,
                'environment' => wp_get_environment_type(), 'sapi' => PHP_SAPI,
                'opcache' => ini_get('opcache.enable'));
        },
    ));
});

// Independent instrumentation for the controlled query-regression fixture.
// The repaired plugin's self-reported query count is never the sole oracle.
if (isset($_SERVER['REQUEST_URI']) && strpos($_SERVER['REQUEST_URI'], '/wp-json/fg-lab/v1/summary') === 0) {
    $fg_measured_reads = 0;
    add_filter('query', function($sql) use (&$fg_measured_reads) {
        global $wpdb;
        if ($sql === "SELECT COUNT(*) FROM {$wpdb->posts} WHERE post_status='publish' AND post_type='post'") {
            $fg_measured_reads++;
        }
        return $sql;
    }, 999);
    register_shutdown_function(function() use (&$fg_measured_reads) {
        file_put_contents(WP_CONTENT_DIR . '/fg-lab-query-count.json', json_encode(array('queries' => $fg_measured_reads)));
    });
}
