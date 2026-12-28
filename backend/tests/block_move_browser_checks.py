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


def check_block_move(driver, result, mobile, positioning=None):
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

    def mouse(kind, point, pressed=False, shift=False, modifiers=0, count=1):
        driver.call('Input.dispatchMouseEvent', {
            'type': kind, 'x': point[0], 'y': point[1],
            'button': 'none' if kind == 'mouseMoved' else 'left',
            'buttons': int(pressed), 'clickCount': count, 'modifiers': (8 if shift else 0) | modifiers,
        })

    def key(name, shift=False, ctrl=False):
        for kind in ('keyDown', 'keyUp'):
            driver.call('Input.dispatchKeyEvent', {
                'type': kind, 'key': name, 'code': 'Key'+name.upper() if len(name)==1 else name,
                'modifiers': (8 if shift else 0) | (2 if ctrl else 0),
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

    def frame_layout():
        return driver.evaluate("""(() => {
            const frame=$('site-frame').getBoundingClientRect();
            const panel=$('preview-canvas').parentElement.getBoundingClientRect();
            return [frame.left-panel.left,frame.top-panel.top,frame.width,frame.height];
        })()""")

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

    def stage_offset(name):
        open_settings(name)
        driver.evaluate("""const field=$('element-offset-x');
            field.value=8;
            field.dispatchEvent(new Event('input',{bubbles:true}));""")
        wait(lambda: translate(name).split()[0] == '8px', 'existing offset draft is shown')

    def add_to_group(*names):
        driver.evaluate(f"""for (const name of {json.dumps(names)}) {{
            const node_id=siteTools.outline.find(node=>node.name===name).id;
            $('site-frame').contentWindow.postMessage({{vavicraft:visualEditor.channel,type:'select-node',node_id,toggle:true}},'*');
        }}""")
        wait(lambda: driver.evaluate(f"siteTools.selectedNodes.size==={len(names)+1} && !$('group-position').hidden"),
             'position menu shown for group')

    def position_group(action):
        visible = driver.evaluate(f"""(() => {{
            const menu=$('group-position');
            menu.open=true;
            const button=menu.querySelector('[data-position={action}]');
            const r=button.getBoundingClientRect();
            const visible=r.left>=0 && r.right<=innerWidth &&
                button.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2));
            button.click();
            return visible;
        }})()""")
        check(visible, f'{action} menu action fits and is clickable')

    def check_alignment():
        names = ['qa-first', 'qa-second', 'qa-third']
        stage_offset(names[0])
        add_to_group(*names[1:])
        original = [element_box(name) for name in names]
        version = current_version()
        actions = [('left',0,2,0), ('center',0,2,.5), ('right',0,2,1),
                   ('top',1,3,0), ('middle',1,3,.5), ('bottom',1,3,1)]
        for action, start, end, ratio in actions:
            low = min(rect[start] for rect in original)
            high = max(rect[end] for rect in original)
            target = low+(high-low)*ratio

            def aligned():
                rects = [element_box(name) for name in names]
                return all(abs(rect[start]+(rect[end]-rect[start])*ratio-target) < 1 and
                           abs(rect[1-start]-before[1-start]) < .02
                           for rect, before in zip(rects, original))

            position_group(action)
            check(wait(aligned, f'{action} aligns visible boxes'), f'{action} aligns visible boxes')
            check(current_version()==version and driver.evaluate('visualEditor.undoEdits.length===2'),
                  f'{action} creates one draft operation')
            key('z', ctrl=True)
            wait(lambda: [element_box(name) for name in names] == original, f'{action} undo restores the group')
            check(driver.evaluate('visualEditor.drafts.size===1'), f'{action} undo preserves the earlier draft')
            if action=='bottom':
                key('z', shift=True, ctrl=True)
                wait(aligned, 'redo restores group alignment')
                key('s', ctrl=True)
                after_save(version)
                check(aligned(), 'saved version matches the aligned preview')
                check(all(part in page_source() for part in ('--vavicraft-offset', 'id="qa-third"')),
                      'saved source contains the offsets')

        open_settings(names[0])
        add_to_group('qa-other')
        position_group('left')
        wait(lambda: 'одного контейнера' in driver.evaluate("$('toast').textContent"),
             'different containers explain why alignment is unavailable')
        check(not driver.evaluate('visualEditor.hasDrafts()'), 'different containers produce no edits')

    def check_distribution():
        names = ['qa-first', 'qa-second', 'qa-third', 'qa-fourth']
        version = current_version()
        stage_offset('qa-second')
        add_to_group('qa-fourth')
        position_group('distribute-x')
        wait(lambda: 'три элемента' in driver.evaluate("$('toast').textContent"), 'distribution needs three elements')
        check(driver.evaluate('visualEditor.undoEdits.length===1'), 'two elements keep the previous draft only')

        # Select in a different order than the elements appear on either axis.
        open_settings('qa-second')
        add_to_group('qa-fourth', 'qa-first', 'qa-third')
        original = [element_box(name) for name in names]
        axes = (1, 0) if mobile else (0, 1)
        for axis in axes:
            action = ('distribute-x', 'distribute-y')[axis]
            far = axis+2
            gap = (original[-1][far]-original[0][axis]
                   -sum(rect[far]-rect[axis] for rect in original))/(len(names)-1)

            def distributed():
                rects = [element_box(name) for name in names]
                return rects[0]==original[0] and rects[-1]==original[-1] and all(
                    abs(after[axis]-before[far]-gap)<1
                    for before, after in zip(rects, rects[1:])) and all(
                    abs(rect[1-axis]-before[1-axis])<.02 and abs(rect[3-axis]-before[3-axis])<.02
                    for rect, before in zip(rects, original))

            position_group(action)
            check(wait(distributed, f'{action} creates equal gaps and anchors endpoints'),
                  f'{action} creates equal gaps and anchors endpoints')
            check(current_version()==version and driver.evaluate('visualEditor.undoEdits.length===2'),
                  f'{action} adds one draft operation')
            driver.evaluate("$('toast').hidden=true")
            position_group(action)
            wait(lambda: driver.evaluate("!$('toast').hidden && $('toast').textContent.includes('уже распределены')"),
                 f'{action} is idempotent')
            check(driver.evaluate('visualEditor.undoEdits.length===2'), f'{action} repeat adds no history')
            key('z', ctrl=True)
            wait(lambda: [element_box(name) for name in names]==original, f'{action} undo restores the group')
            check(driver.evaluate('visualEditor.drafts.size===1'), f'{action} undo preserves the earlier draft')
            if axis==axes[-1]:
                key('z', shift=True, ctrl=True)
                wait(distributed, f'{action} redo restores distribution')
                key('s', ctrl=True)
                after_save(version)
                check(distributed(), 'saved version preserves equal gaps and endpoints')

        open_settings('qa-first')
        add_to_group('qa-second', 'qa-other')
        position_group('distribute-y')
        wait(lambda: 'одного контейнера' in driver.evaluate("$('toast').textContent"), 'distribution needs one container')
        open_settings('qa-first')
        add_to_group('qa-tight', 'qa-second')
        position_group('distribute-x')
        wait(lambda: 'недостаточно места' in driver.evaluate("$('toast').textContent"), 'distribution refuses overlap')
        check(not driver.evaluate('visualEditor.hasDrafts()'), 'invalid distribution leaves no draft')

    try:
        source = SOURCE
        if positioning:
            source = '''<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">
            <style>body{margin:0}section{height:240px;position:relative}
            article{position:absolute;background:#ccd}</style>
            <section><article id="qa-first" style="left:12px;top:15px;width:50px;height:24px">Один</article>
            <article id="qa-second" style="left:84px;top:60px;width:80px;height:36px">Два</article>
            <article id="qa-third" style="left:176px;top:130px;width:64px;height:44px">Три</article>
            <article id="qa-fourth" style="left:253px;top:202px;width:38px;height:27px">Четыре</article>
            <article id="qa-tight" style="left:40px;top:40px;width:96px;height:75px">Пять</article></section>
            <section><article id="qa-other">Другой контейнер</article></section>'''
        driver.evaluate(f"""(async()=>{{
          const project=await api('/api/projects/'+currentProject.id+'/source',{{method:'POST',
            body:JSON.stringify({{base_version_id:currentProject.version.id,files:{{'index.html':{json.dumps(source)}}}}})}});
          renderProject(project);
          visualEditor.setMode('edit');
        }})()""")
        wait(lambda: driver.evaluate('siteTools.ready && visualEditor.mode==="edit"'), 'edit preview ready')
        driver.evaluate("$('site-frame').scrollIntoView({block:'center'})")
        attach_preview()
        driver.evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
        if positioning=='align':
            check_alignment()
            return
        if positioning=='distribute':
            check_distribution()
            return

        # Use the same mouse gesture at both widths. The fixture stacks these siblings on mobile.
        if mobile:
            driver.call('Emulation.setTouchEmulationEnabled', {'enabled': False})
        try:
            first = element_box('qa-from')
            start = (first[0]+24, first[1]+8)
            mouse('mouseMoved', start, shift=True)
            mouse('mousePressed', start, True, shift=True)
            for delta, expected_gap in [(-10,22), (-20,32), (18,None)]:
                end = (start[0],start[1]+delta) if mobile else (start[0]+delta,start[1])
                mouse('mouseMoved', end, True, True, modifiers=1)
                label = call_node(element('readout gap-label'), '''function(){
                    const r=this.getBoundingClientRect();
                    return this.hidden ? null : [this.textContent,r.left>=0 && r.right<=innerWidth &&
                        r.top>=0 && r.bottom<=innerHeight];
                }''')
                check(label == ([f'{expected_gap} px', True] if expected_gap else None),
                      f'sibling gap tracks movement at {delta}px')
                if expected_gap:
                    line = element_box('gap-line')
                    length = line[3]-line[1] if mobile else line[2]-line[0]
                    check(abs(length-expected_gap)<1, f'gap line spans {expected_gap}px between siblings')
            mouse('mouseMoved', start, True, True, modifiers=1)
            key('Escape')
            mouse('mouseReleased', start, shift=True)
            check(call_node(element('readout gap-label'), 'function(){return this.hidden}') and
                  call_node(element('gap-line'), 'function(){return this.hidden}') and
                  driver.evaluate('!visualEditor.hasDrafts()'), 'cancelling the gap gesture leaves no draft or overlay')

            for name, dx, side in [('qa-from', -24, 'слева'), ('qa-to', 24, 'справа')]:
                bounds = element_box(name)
                start = (bounds[0]+32 if dx<0 else bounds[2]-32, bounds[1]+8)
                end = (start[0]+dx, start[1])
                mouse('mouseMoved', start, shift=True)
                mouse('mousePressed', start, True, shift=True)
                mouse('mouseMoved', end, True, True, modifiers=1)
                warning = call_node(element('overflow-warning'), '''function(){
                    const r=this.getBoundingClientRect();
                    return this.hidden ? null : [this.textContent,r.left>=0 && r.right<=innerWidth &&
                        r.top>=0 && r.bottom<=innerHeight];
                }''')
                check(warning == [f'За краем экрана · {side} 12 px', True],
                      f'overflow warning indicates the {side} edge and fits in the preview')
                mouse('mouseMoved', start, True, True, modifiers=1)
                check(call_node(element('overflow-warning'), 'function(){return this.hidden}'),
                      f'warning clears when the element is back inside from {side}')
                key('Escape')
                mouse('mouseReleased', start, shift=True)
            check(driver.evaluate('!visualEditor.hasDrafts()'), 'checking overflow leaves no draft')
        finally:
            if mobile:
                driver.call('Emulation.setTouchEmulationEnabled', {'enabled': True})

        def selected_names():
            return driver.evaluate("siteTools.outline.filter(node=>siteTools.selectedNodes.has(node.id)).map(node=>node.name)")

        if not mobile:
            for name, modifiers, expected_names in [
                ('qa-from', 0, ['qa-from']),
                ('qa-to', 2, ['qa-from', 'qa-to']),
                ('qa-to', 2, ['qa-from']),
            ]:
                bounds = element_box(name)
                point = (bounds[0]+22, bounds[1]+8)
                mouse('mouseMoved', point, modifiers=modifiers)
                mouse('mousePressed', point, True, modifiers=modifiers)
                mouse('mouseReleased', point, modifiers=modifiers)
                wait(lambda: selected_names()==expected_names, 'Ctrl+click toggles membership')
                if len(expected_names)>1:
                    check(call_node(element('selection secondary-selection'), 'function(){return !this.hidden}'),
                          'group shows a second outline inside the preview')
            check(selected_names()==['qa-from'], 'Ctrl+click adds and then removes an element')

        driver.evaluate("$('element-tree').click(); $('outline-multiple').click()")
        for name in ('qa-card', 'qa-anchor'):
            driver.evaluate(f"""$('outline-list').querySelector('[data-node="'+
                siteTools.outline.find(node=>node.name==={json.dumps(name)}).id+'"]').click()""")
            wait(lambda: name in selected_names(), 'outline toggles an element into the selection')
            check(driver.evaluate("$('element-panel').hidden"),
                  f'group selection mode keeps individual settings closed for {name}')
        wait(lambda: all(name in selected_names() for name in ('qa-card', 'qa-anchor')),
             'outline selection mode adds elements without a keyboard modifier')
        check(driver.evaluate("""!$('outline-panel').hidden &&
            $('outline-list').querySelectorAll('[aria-pressed=true]').length===siteTools.selectedNodes.size &&
            $('element-panel').hidden && !visualEditor.hasDrafts()"""),
              'outline reflects the group without opening individual settings or creating a draft')
        driver.evaluate("$('outline-close').click()")

        source_box = element_box('qa-card')
        card = (source_box[2]-8, source_box[1]+8)
        (tap if mobile else click)(card)
        wait(lambda: selected_names()==['qa-card'], 'ordinary click replaces the group with one element')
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
        check(driver.evaluate("$('undo-visual').disabled"), 'saved cross-container move is outside draft undo')
        if mobile:
            first, second = element_box('qa-from'), element_box('qa-to')
            check(abs(first[0]-second[0]) < 1 and second[1] > first[3], 'page columns remain stacked on a narrow screen')
        driver.evaluate("$('site-frame').scrollIntoView({block:'center'})")
        driver.evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
        before_draft = frame_layout()
        if mobile:
            open_settings('qa-card')
            check(driver.evaluate('!$("element-offset-settings").hidden'), 'numeric shift controls visible on mobile')
            enter_offset(12, -8)
        else:
            button = element_box('qa-button')
            def double_click(point):
                for count in (1,2):
                    mouse('mousePressed', point, True, count=count)
                    mouse('mouseReleased', point, count=count)
            double_click((button[0]+3,(button[1]+button[3])/2))
            wait(lambda: driver.evaluate("!$('element-panel').hidden && $('element-title').textContent.includes('<button>')"),
                 'double click on button padding opens its settings')
            driver.evaluate("$('close-element').click()")
            double_click(((button[0]+button[2])/2,(button[1]+button[3])/2))
            inline = element('Редактировать текст на странице')
            check(call_node(inline, 'function(){return this.value}')=='Открыть','double click on the label opens inline editing')
            driver.call('Input.insertText', {'text':' меню'})
            key('Enter')
            def button_text():
                return call_node(element('qa-button'), 'function(){return this.textContent}')
            wait(lambda: button_text()=='Открыть меню', 'inline edit is painted')
            before_text_version = current_version()
            key('z', ctrl=True)
            wait(lambda: button_text()=='Открыть', 'Ctrl+Z undoes inline typing')
            check(current_version()==before_text_version and driver.evaluate('!visualEditor.hasDrafts()'),
                  'undoing typing creates no version')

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
            mouse('mouseMoved', start)
            mouse('mousePressed', start, True)
            driver.evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
            mouse('mouseMoved', finish, True)
            def shifted():
                current = element_box('qa-button')
                return abs(current[0]-before[0]-12)<1 and abs(current[1]-before[1]+8)<1
            try:
                wait(shifted, 'Plain drag moves the nested button 12px right and 8px up in preview')
            except AssertionError as error:
                pointer = driver.call('Runtime.evaluate', {'expression':'window.qaPointer','returnByValue':True}, frame_session)['result'].get('value')
                raise AssertionError(f'{error}: {before} → {element_box("qa-button")}, translate={translate("qa-button")}, events={pointer}') from error
            check(True, 'precise mouse drag follows the pointer')
            mouse('mouseReleased', finish)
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
        check(frame_layout()==before_draft, 'the draft bar leaves preview position and size unchanged')
        check(driver.evaluate("""(() => {
            const canvas=$('preview-canvas').getBoundingClientRect();
            const bar=$('visual-draft-bar').getBoundingClientRect();
            const save=$('apply-visual-drafts');
            const rect=save.getBoundingClientRect();
            return bar.width>0 && bar.left>=canvas.left && bar.right<=canvas.right &&
                bar.bottom<=canvas.bottom && save.contains(document.elementFromPoint(rect.x+rect.width/2,rect.y+rect.height/2));
        })()"""), 'floating save is inside the canvas and reachable')
        unshifted_version = current_version()
        if mobile:
            driver.evaluate("$('apply-visual-drafts').click()")
        else:
            key('s', ctrl=True)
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
        check(driver.evaluate("$('undo-visual').disabled && $('redo-visual').disabled"),
              'saving starts a new draft history')
        driver.evaluate("document.dispatchEvent(new KeyboardEvent('keydown',{ctrlKey:true,code:'KeyZ'}))")
        check(current_version()==shifted_version and page_source()==shifted_page, 'Ctrl+Z leaves saved source intact')

        driver.evaluate("$('site-frame').scrollIntoView({block:'center'})")
        driver.evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
        bounds = element_box('qa-anchor')
        start = (bounds[0]+28, bounds[1]+24)
        (tap if mobile else click)(start)
        wait(lambda: driver.evaluate("visualEditor.selection?.node_id===siteTools.outline.find(node=>node.name==='qa-anchor').id"),
             'anchor selected before resizing')
        if not mobile:
            # The anchor starts 5px left and 4px below its parent's content corner.
            for modifiers, expected_shift in [(0,'none'), (1,'2px -2px'), (2,'16px 24px')]:
                end = ((start[0]+18,start[1]+18) if modifiers==2 else (start[0]+7,start[1]-6))
                mouse('mousePressed', start, True, True, modifiers)
                mouse('mouseMoved', end, True, True, modifiers)
                actual = translate('qa-anchor')
                check(actual==expected_shift, f'guide / free / grid modifier {modifiers}: {actual}')
                if modifiers==0:
                    check(call_node(element('guide vertical'), 'function(){return !this.hidden}') and
                          call_node(element('guide horizontal'), 'function(){return !this.hidden}'),
                          'both alignment guides are visible while snapped')
                key('Escape')
                mouse('mouseReleased', end, shift=True)
                check(translate('qa-anchor')=='-5px 4px' and driver.evaluate('!visualEditor.hasDrafts()'),
                      f'Escape cancels gesture {modifiers} without a draft')
            key('ArrowRight')
            key('ArrowUp', True)
            wait(lambda: translate('qa-anchor')=='-4px -6px', 'arrow nudge and Shift nudge')
            wait(lambda: driver.evaluate("!$('visual-draft-bar').hidden"),'nudge is a draft')

        driver.evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
        bounds = element_box('qa-anchor')
        corner = (bounds[2]-1, bounds[3]-1)
        end = (corner[0]-65,corner[1]+34)
        if mobile:
            for kind,point in [('touchStart',corner), ('touchMove',end), ('touchEnd',None)]:
                driver.call('Input.dispatchTouchEvent', {
                    'type':kind, 'touchPoints':[{'x':point[0],'y':point[1]}] if point else [],
                })
        else:
            mouse('mouseMoved',corner)
            mouse('mousePressed',corner,True)
            mouse('mouseMoved',end,True)
            if abs(element_box('qa-anchor')[2]-bounds[2])<2:
                raise AssertionError(f'corner did not resize: {bounds} → {element_box("qa-anchor")}, grip={box(element("grip se"))}')
            mouse('mouseReleased',end)
        wait(lambda: driver.evaluate("visualEditor.dirty.has('element-width') && visualEditor.dirty.has('element-height')"),
             'corner drag updates responsive width and minimum height')
        def resized():
            rect=element_box('qa-anchor')
            return abs(rect[2]-rect[0]-(bounds[2]-bounds[0]-65))<2 and abs(rect[3]-rect[1]-90)<2
        check(resized(), 'preview follows corner movement')
        driver.evaluate("$('undo-visual').click()")
        wait(lambda: abs(element_box('qa-anchor')[2]-bounds[2])<2, 'undo restores only the previous width')
        if not mobile:
            check(translate('qa-anchor')=='-4px -6px', 'undo resize leaves earlier nudges in the draft')
        driver.evaluate("$('redo-visual').click()")
        wait(resized, 'redo restores exact draft dimensions')
        version=current_version()
        driver.evaluate("$('apply-visual-drafts').click()")
        after_save(version)
        resized_page=page_source()
        check(resized() and 'width: ' in resized_page and '% !important' in resized_page and
              'min-height: 90px' in resized_page and 'box-sizing: border-box' in resized_page,
              'saved dimensions match preview and width is responsive')
        if not mobile:
            check(translate('qa-anchor')=='-4px -6px', 'resize preserves pending keyboard moves')

        active = current_version()
        driver.evaluate('loadVersionHistory()')
        count = driver.evaluate("$('versions-list').children.length")
        check(driver.evaluate("""![...$('versions-list').querySelector('.active').querySelectorAll('button')]
          .some(button=>button.textContent==='Удалить')"""), 'current version has no delete action')
        delete = """[...$('versions-list').querySelectorAll('button')].find(button=>button.textContent==='Удалить').click()"""
        driver.evaluate(delete)
        wait(lambda: driver.evaluate("$('delete-version-dialog').open"), 'delete requires confirmation')
        driver.evaluate("$('cancel-version-delete').click()")
        wait(lambda: driver.evaluate('!versionTools.deleteTarget'), 'cancel settles before reopening confirmation')
        check(driver.evaluate("$('versions-list').children.length")==count, 'cancel preserves all saved versions')
        driver.evaluate(delete)
        driver.evaluate("$('confirm-version-delete').click()")
        wait(lambda: driver.evaluate(f"!busy && !$('delete-version-dialog').open && $('versions-list').children.length==={count-1}"),
             'confirmed deletion removes one historical version')
        check(current_version()==active and page_source()==resized_page, 'deletion preserves the current source')
        driver.evaluate("$('close-versions').click()")
    except (AssertionError, RuntimeError, StopIteration) as error:
        result['errors'].append('Block move: '+str(error))
