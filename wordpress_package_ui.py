"""Package approvals in the application; only trusted server-bound lab contexts.

No URL, credential, server path or unsigned package can be submitted by the UI.
A real-site factory remains disabled until its own admission is validated.
"""

def render_wordpress_package_ui(st_module=None, *, context=None):
    if st_module is None:
        import streamlit as st_module
    ui=st_module
    with ui.expander('WordPress plugin package update',expanded=False):
        if context is None:
            ui.info('Plugin updates require an authorized isolated environment and a verified package. No website changes are enabled.')
            return {'available':False,'changes_applied':False}
        engine=context['engine'];identity=context['identity'];target=context['target']
        if not target['origin'].endswith('.test'):raise PermissionError('Production package UI disabled')
        import hashlib,json
        state=None
        if hasattr(ui,'session_state'):
            binding=json.dumps([target,context['identity'],context['candidate']],sort_keys=True)
            key='fg_package_context_'+hashlib.sha256(binding.encode()).hexdigest()
            state=ui.session_state.setdefault(key,{})
            for field in ('plan','result'):
                if field in state:context[field]=state[field]
        ui.write(context.get('summary',target['resource']))
        ui.caption('Authorized isolated WordPress package update. Backup and independent checks are required.')
        if ui.button('Review plugin update',key='fg_package_review'):
            context['plan']=engine.propose(target,context['candidate'],context['evidence'],**identity)['plan_id']
            context.pop('result',None)
            if state is not None:
                state['plan']=context['plan'];state.pop('result',None)
        if context.get('result'):
            ui.json(context['result']);return context['result']
        if not context.get('plan'):return {'available':True,'changes_applied':False}
        confirmed=ui.checkbox('I approve this exact plugin package update',key='fg_package_approve_'+context['plan'])
        if ui.button('Apply approved plugin update',key='fg_package_apply',disabled=not confirmed):
            from contextlib import nullcontext
            with context.get('capacity',nullcontext)():
                token=engine.approve(context['plan'],confirmed=confirmed,**identity)
                context['result']=engine.apply(context['plan'],token,**identity)
            if state is not None:state['result']=context['result']
        if context.get('result'):ui.json(context['result'])
        return context.get('result',{'available':True,'changes_applied':False})
