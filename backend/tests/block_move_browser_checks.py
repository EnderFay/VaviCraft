"""Exercise the visual move with Chrome input and the version API."""
import json
import time


SOURCE = '''<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{margin:0;padding:12px;font:14px Arial}
main{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
section{background:#edf1f6;min-height:180px;padding:16px}
article{min-height:32px;padding:12px;background:white}
@media(max-width:500px){main{grid-template-columns:1fr}}
</style></head><body><main>
<section id="qa-from">
<article id="qa-card" style="color:#234567"><h2>Карточка</h2><img src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7" alt="Фото"><button id="qa-button">Открыть</button></article>
</section>
<section id="qa-to"><article id="qa-anchor">Ориентир</article></section>
</main></body></html>'''


def check_block_move(driver, result, mobile):
    frame_session = frame_id = None

    def attach_preview():
        # A new sandboxed document may have a new Chrome target after a version change.
        nonlocal frame_session, frame_id
        targets = driver.call('Target.getTargets')['targetInfos']
        frame = next((target for target in targets if target['type']=='iframe' and target['url']=='about:srcdoc'), None)
        target_id = frame['targetId'] if frame else None
        if target_id != frame_id:
            frame_id = target_id
            frame_session = (driver.call('Target.attachToTarget', {'targetId': frame_id, 'flatten': True})['sessionId']
                             if frame_id else None)


    def check(value, label):
        result['checks'][label] = bool(value)
        if not value:
            result['errors'].append(label)

    def wait(read, label):
        for _ in range(100):
            if value := read():
                return value
            time.sleep(.05)
        raise AssertionError(label)

    def current_version():
        return driver.evaluate('currentProject.version.id')

    def page_source():
        return driver.evaluate("api('/api/projects/'+currentProject.id+'/files').then(data=>data.files['index.html'])")

    def mouse(kind, point, pressed=False, shift=False):
        driver.call('Input.dispatchMouseEvent', {
            'type': kind, 'x': point[0], 'y': point[1],
            'button': 'none' if kind == 'mouseMoved' else 'left',
            'buttons': int(pressed), 'clickCount': 1, 'modifiers': 8 if shift else 0,
        })

    def click(point):
        mouse('mouseMoved', point)
        mouse('mousePressed', point, True)
        mouse('mouseReleased', point)

    def tap(point):
        driver.call('Input.dispatchTouchEvent', {
            'type': 'touchStart', 'touchPoints': [{'x': point[0], 'y': point[1]}],
        })
        driver.call('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})

    def nodes(node):
        yield node
        for child in [*node.get('children', []), *node.get('shadowRoots', [])]:
            yield from nodes(child)
        if 'contentDocument' in node:
            yield from nodes(node['contentDocument'])

    def frame_nodes():
        root = driver.call('DOM.getDocument', {'depth': -1, 'pierce': True}, frame_session)['root']
        return nodes(root)

    def call_node(node_id, function):
        node = driver.call('DOM.resolveNode', {'nodeId': node_id}, frame_session)['object']
        return driver.call('Runtime.callFunctionOn', {
            'objectId': node['objectId'], 'returnByValue': True,
            'functionDeclaration': function,
        }, frame_session)['result'].get('value')

    def box(node_id):
        bounds = call_node(node_id, 'function(){const r=this.getBoundingClientRect();return [r.left,r.top,r.right,r.bottom]}')
        x, y = driver.evaluate("[$('site-frame').getBoundingClientRect().left+$('site-frame').clientLeft,"+
                               "$('site-frame').getBoundingClientRect().top+$('site-frame').clientTop]")
        return (bounds[0]+x, bounds[1]+y, bounds[2]+x, bounds[3]+y)

    def element(element_id):
        node = next((node for node in frame_nodes() if element_id in node.get('attributes', [])), None)
        if node is None:
            raise AssertionError('Preview element missing: '+element_id)
        return node['nodeId']

    def element_box(element_id):
        return box(element(element_id))

    def translate(element_id):
        return call_node(element(element_id), 'function(){return getComputedStyle(this).translate}')

    def after_save(version):
        wait(lambda: driver.evaluate('!busy && siteTools.ready') and current_version() != version, 'saved version ready')
        attach_preview()

    def open_settings(element_id):
        driver.evaluate(f"""(() => {{
          const id=siteTools.outline.find(node=>node.name==={json.dumps(element_id)}).id;
          $('site-frame').contentWindow.postMessage({{vavicraft:visualEditor.channel,type:'select-node',node_id:id}},'*');
        }})()""")
        wait(lambda: driver.evaluate(f"""!$('element-panel').hidden &&
          visualEditor.selection?.node_id===siteTools.outline.find(node=>node.name==={json.dumps(element_id)}).id"""),
             'element settings open')

    def enter_offset(x, y):
        driver.evaluate(f"""for(const [axis,value] of [['x',{x}],['y',{y}]]){{
          const field=$('element-offset-'+axis);
          field.value=value;
          field.dispatchEvent(new Event('input',{{bubbles:true}}));
        }}""")

    try:
        driver.evaluate(f"""(async()=>{{
          const project=await api('/api/projects/'+currentProject.id+'/source',{{method:'POST',
            body:JSON.stringify({{base_version_id:currentProject.version.id,files:{{'index.html':{json.dumps(SOURCE)}}}}})}});
          renderProject(project);
          visualEditor.setMode('edit');
        }})()""")
        wait(lambda: driver.evaluate('siteTools.ready && visualEditor.mode==="edit"'), 'edit preview ready')
        driver.evaluate("$('site-frame').scrollIntoView({block:'center'})")
        attach_preview()
        driver.evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
        source_box = element_box('qa-card')
        card = (source_box[2]-8, source_box[1]+8)
        (tap if mobile else click)(card)
        wait(lambda: driver.evaluate('!$("element-move").hidden'), 'selected card has a move action')
        check(not any('⠿' in node.get('nodeValue', '') for node in frame_nodes()), 'preview has no drag handle')
        open_settings('qa-card')
        initial = current_version()
        driver.evaluate("$('element-move').click()")
        wait(lambda: driver.evaluate('$("element-move-dialog").open'), 'settings open the move dialog')
        if mobile:
            check(driver.evaluate("""(() => {
              const rect=$('element-move-dialog').getBoundingClientRect();
              return innerWidth===360 && rect.left>=0 && rect.right<=innerWidth &&
                document.activeElement===$('move-target');
            })()"""), 'move dialog fits 360px and focuses the destination')
        driver.evaluate("""(() => {
          const field=$('move-target');
          field.value=siteTools.outline.find(node=>node.name==='qa-to').id;
          field.dispatchEvent(new Event('change'));
          $('move-position').value='inside';
          $('move-form').requestSubmit();
        })()""")
        after_save(initial)
        original = SOURCE[SOURCE.index('<article id="qa-card"'):SOURCE.index('</article>')+len('</article>')]
        expected = SOURCE.replace(original, '').replace('Ориентир</article>', 'Ориентир</article>'+original)
        check(page_source() == expected, 'cross-container move preserves nested content and styles byte for byte')
        moved = current_version()
        driver.evaluate("$('undo-visual').click()")
        after_save(moved)
        check(page_source() == SOURCE, 'undo restores the original HTML')
        undone = current_version()
        driver.evaluate("$('redo-visual').click()")
        after_save(undone)
        check(page_source() == expected, 'redo restores the moved HTML')
        if mobile:
            first, second = element_box('qa-from'), element_box('qa-to')
            check(abs(first[0]-second[0]) < 1 and second[1] > first[3], 'page columns remain stacked on a narrow screen')
        driver.evaluate("$('site-frame').scrollIntoView({block:'center'})")
        driver.evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
        if mobile:
            open_settings('qa-card')
            check(driver.evaluate('!$("element-offset-settings").hidden'), 'numeric shift controls visible on mobile')
            enter_offset(12, -8)
        else:
            driver.evaluate(r"""(() => {
              window.qaLegacyServer=true;
              window.qaFetch=window.fetch;
              window.fetch=async(url,options)=>{
                if(qaLegacyServer&&/\/elements(?:\/preview|\/batch)?$/.test(url)){
                  if(url.endsWith('/preview')) await new Promise(resolve=>setTimeout(resolve,300));
                  return Response.json({detail:[{type:'extra_forbidden',loc:['body','styles','offset']}]},{status:422});
                }
                return qaFetch(url,options);
              };
            })()""")
            open_settings('qa-card')
            before = element_box('qa-button')
            start = (before[0]+8,before[1]+8)
            finish = (start[0]+12,start[1]-8)
            if frame_session:
                driver.call('Runtime.evaluate', {'expression': """{
                  window.qaPointer=[];
                  for(const type of ['pointerdown','pointermove','pointerup','lostpointercapture','blur']){
                    window.addEventListener(type,event=>qaPointer.push(
                      [type,event.shiftKey,event.buttons,event.target?.id,event.clientX,event.clientY]),true);
                  }
                }"""}, frame_session)
            mouse('mouseMoved', start, shift=True)
            mouse('mousePressed', start, True, shift=True)
            driver.evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
            mouse('mouseMoved', finish, True, shift=True)
            def shifted():
                current = element_box('qa-button')
                return abs(current[0]-before[0]-12)<1 and abs(current[1]-before[1]+8)<1
            try:
                wait(shifted, 'Shift drag moves the nested button 12px right and 8px up in preview')
            except AssertionError as error:
                pointer = driver.call('Runtime.evaluate', {'expression':'window.qaPointer','returnByValue':True}, frame_session)['result'].get('value')
                raise AssertionError(f'{error}: {before} → {element_box("qa-button")}, translate={translate("qa-button")}, events={pointer}') from error
            check(True, 'precise mouse drag follows the pointer')
            mouse('mouseReleased', finish, shift=True)
            check(translate('qa-button') == '12px -8px', 'button stays shifted immediately after release')
            wait(lambda: driver.evaluate("$('visual-draft-error').textContent.includes('Перезапустите VaviCraft')"),
                 'old backend is diagnosed')
            check(translate('qa-button') == '12px -8px', 'rejected preview retains the local shift')
            open_settings('qa-anchor')
            enter_offset(-5, 4)
            open_settings('qa-button')
            check(driver.evaluate("$('element-offset-x').value==='12' && $('element-offset-y').value==='-8'"),
                  'switching elements retains draft values')
            driver.evaluate("$('apply-visual-drafts').click()")
            wait(lambda: driver.evaluate("!busy && $('visual-draft-error').textContent.includes('Перезапустите VaviCraft')"),
                 'old backend also reports rejected save')
            check(driver.evaluate("!$('visual-draft-bar').hidden && visualEditor.drafts.size===2"),
                  'failed batch save retains the draft panel and both edits')
            driver.evaluate('qaLegacyServer=false')
        wait(lambda: driver.evaluate('!$("apply-visual-drafts").disabled'), 'shift is ready to save')
        unshifted_version = current_version()
        driver.evaluate("$('apply-visual-drafts').click()")
        after_save(unshifted_version)
        offset_style = '--vavicraft-offset: 12px -8px !important; translate: var(--vavicraft-offset) !important'
        if mobile:
            shifted_page = expected.replace('style="color:#234567"', f'style="color:#234567; {offset_style}"')
        else:
            shifted_page = expected.replace('id="qa-button"', f'id="qa-button" style="{offset_style}"').replace('id="qa-anchor"',
                'id="qa-anchor" style="--vavicraft-offset: -5px 4px !important; translate: var(--vavicraft-offset) !important"')
        check(page_source() == shifted_page, 'shift changes only the selected element styling')
        check(driver.evaluate("$('visual-draft-bar').hidden && !visualEditor.hasDrafts()"), 'saved draft panel closes')
        shifted_version = current_version()
        driver.evaluate("$('undo-visual').click()")
        after_save(shifted_version)
        check(page_source() == expected, 'undo removes the precise shift and retains the cross-container move')
        unshifted_version = current_version()
        driver.evaluate("$('redo-visual').click()")
        after_save(unshifted_version)
        check(page_source() == shifted_page, 'redo reapplies the precise shift')
    except (AssertionError, RuntimeError, StopIteration) as error:
        result['errors'].append('Block move: '+str(error))
