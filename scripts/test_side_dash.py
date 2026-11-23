#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean Howell.
"""Drive Sinbad's grounded side tilt on both controllers, with frame-by-frame checks."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess

from test_mac_two_player import decode, pixels


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('boothush','rom','output'):
        parser.add_argument('--'+key, required=True, type=Path)
    parser.add_argument('--gif',action='store_true',help='save the two captured P1-right sequences as a gameplay GIF')
    parser.add_argument('--stationary-rom',type=Path,help='compare identical input against the preceding title build')
    parser.add_argument('--side-throw',action='store_true',help='check defender launch, hitstun and recovery')
    parser.add_argument('--hitstop',action='store_true',help='check shared six-tick pause at a side-throw impact')
    parser.add_argument('--ledge-stop',action='store_true',help='check the side-tilt stop at both arena edges for both fighters')
    args = parser.parse_args()
    if args.hitstop and not args.side_throw:parser.error('--hitstop requires --side-throw')
    exe,rom = (p.resolve(strict=True) for p in (args.boothush,args.rom))
    out = args.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    identities = {'rom_sha256':digest(rom.read_bytes()),'executable_sha256':digest(exe.read_bytes())}

    def capture(name,events,index,vbls,selected=rom):
        frames,witness = out/(name+'.pbmseq'),out/(name+'.keys')
        thrown = args.side_throw and selected==rom
        freezes = thrown and args.hitstop
        size = 118 if freezes else 117 if thrown else 113
        cycles=max(15000000,(vbls[-1]+2)*131000)
        cmd = [str(exe),'--machine','mac128k','--rom',str(selected),'--cycles',str(cycles),
               '--timeout-ms','20000','--mouse-button','2000000:1','--mouse-button','2400000:0',
               '--capture-memory',f'0xb00:{size}','--capture-series',str(frames),'--keyboard-witness',str(witness)]
        for frame in vbls:cmd += ['--capture-vbl',str(frame)]
        for cycle,key,down in events:cmd += ['--key',f'{cycle}:{key}:{down}']
        run = subprocess.run(cmd,check=True,capture_output=True,text=True,timeout=30,
                             creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        (out/(name+'.json')).write_text(run.stdout,encoding='utf-8')
        data=json.loads(run.stdout)
        series=data['frame_series']
        assert data['status']=='cycle_limit' and series['rom_sha256']==digest(selected.read_bytes())
        assert series['executable_sha256']==identities['executable_sha256']
        assert series['processed']==len(vbls) and not any(series[k] for k in ('pending','missing_images','dropped'))
        assert not any(data['keyboard_witness'][k] for k in ('pending','rejected','dropped'))
        deliveries = [int(parts[3]) for row in witness.read_text().splitlines()[2:]
                      if (parts:=row.split())[2]=='key_delivered']
        assert deliveries==[(key<<1)|1|(0 if down else 128) for _,key,down in events]
        blob=frames.read_bytes()
        rows=[]
        for sample in series['samples']:
            mem=bytes.fromhex(sample['memory']['bytes'])
            assert len(mem)==size and mem[73]==2
            state=decode({'memory':{'bytes':mem[:58].hex()}})
            image=blob[sample['offset']:sample['offset']+sample['length']]
            pixels(image,state)
            vel=14 if index==0 else 88
            side=101+2*index
            rows.append(dict(frame=sample['frame'],phase=state['phase'],side=mem[side],
                             clock=mem[side+1],fresh=mem[105+index],speed=int.from_bytes(mem[vel:vel+2],'big',signed=True),
                             x=state['x' if index==0 else 'p2x'],facing=state['facing' if index==0 else 'p2facing'],
                             jump=mem[24 if index==0 else 50],jump_count=mem[31 if index==0 else 57],
                             hits=state['hits' if index==0 else 'p2hits'],damage=state['damage' if index==0 else 'p1damage']))
            if thrown:
                offset=50 if index==0 else 24
                other_vel=88 if index==0 else 14
                rows[-1].update(defender_stun=mem[114-index],defender_jump_count=mem[offset+7],
                                own_stun=mem[113+index],own_vy=int.from_bytes(mem[(26,52)[index]:(28,54)[index]],'big',signed=True),
                                received_damage=state['p1damage' if index==0 else 'damage'],
                                defender_side=mem[103-2*index],defender_x=state['p2x' if index==0 else 'x'],
                                defender_vx=int.from_bytes(mem[other_vel:other_vel+2],'big',signed=True),
                                defender_vy=int.from_bytes(mem[offset+2:offset+4],'big',signed=True),
                                defender_height=int.from_bytes(mem[offset+4:offset+6],'big'),
                                defender_air=mem[offset],defender_attack=mem[44 if index==0 else 32])
            if freezes:
                # Gameplay can still poll key edges and advance the PAL pacing phase.
                # Positions, velocities, attacks, damage, jump and stun must hold.
                fighters=(mem[14:18]+mem[24:30]+mem[31:33]+mem[34:40]+mem[42:43]+mem[44:45]+
                          mem[46:49]+mem[50:56]+mem[57:58]+mem[88:100]+mem[101:109]+mem[111:117])
                rows[-1].update(hitstop=mem[117],fighters=fighters.hex(),screen=digest(image),
                                defender_buttons=[mem[offset+6],mem[45 if index==0 else 33]])
        return rows

    def check_hitstop(rows,expected):
        if not args.hitstop:return
        active=[s for s in rows if s['hitstop']]
        if not expected:
            assert not active
            return
        assert [s['hitstop'] for s in active if s['phase']!=5]==[6,5,4,3,2,1]
        for old,new in zip(rows,rows[1:]):
            if old['hitstop']:
                assert new['hitstop']==old['hitstop']-int(old['phase']!=5)
                assert (new['fighters'],new['screen'])==(old['fighters'],old['screen'])

    results={}
    for index,positive,negative,attack in ((0,0,1,3),(1,4,5,6)):
        for sign,forward,reverse in ((1,positive,negative),(-1,negative,positive)):
            # Place the defender in reach of the moving hit frame for two cases.
            toward = (index==0 and sign==1) or (index==1 and sign==-1)
            away = 4 if index==0 else 1
            setup = [(3150000,away,1),(4800000,away,0)] if toward else []
            events = sorted(setup+[(5000000,forward,1),(5300000,attack,1),(5600000,attack,0),
                                   (5900000,forward,0),(6400000,reverse,1)])
            name=f'p{index+1}_'+('right' if sign>0 else 'left')
            rows = capture(name+'-start',events,index,range(37,69))
            rows += capture(name+'-end',events,index,range(69,101))
            if toward and args.hitstop:
                rows += capture(name+'-recovery',events,index,range(101,111))
            check_hitstop(rows,toward)
            active=[s for s in rows if s['side']]
            assert {s['side'] for s in active}=={1,2,3}
            assert active[0]['speed']==sign*256 and active[0]['side']==1
            assert all(s['facing']==(1 if sign>0 else 2) for s in active)
            assert max(sign*s['speed'] for s in active)==682
            windup_x=active[0]['x']
            recovered=next(s for s in active if s['side']==3 and s['speed']==0)
            ledge_x=(218 if sign>0 else 22)*256
            assert (recovered['x']-windup_x)*sign > 50*256 or (args.ledge_stop and recovered['x']==ledge_x)
            checked=0
            for old,new in zip(rows,rows[1:]):
                if not old['side']:continue
                v=old['speed']
                x=old['x']
                if old['phase']!=5 and not old.get('hitstop'):
                    if not old['fresh'] and old['clock']!=1:
                        v=(sign*max(0,sign*v-96) if old['side']==3 else
                           sign*min(682,sign*v+64) if v else 0)
                    x+=v
                    if args.ledge_stop and not 0x1000<=x<=0xe000:
                        x,v=ledge_x,0
                    else:
                        x=max(0x1000,min(0xe000,x))
                assert (new['speed'],new['x'])==(v,x),(name,old,new)
                checked+=1
            after=[s for s in rows if s['frame']>active[-1]['frame']]
            assert any(s['facing']==(2 if sign>0 else 1) and s['speed']*sign<0 for s in after)
            if toward:assert rows[-1]['hits']==1 and rows[-1]['damage']==(1 if args.side_throw else 2),(name,rows[-1])
            else:assert rows[-1]['hits']==0
            results[name]={'events':events,'checked_intervals':checked,
                           'travel':(recovered['x']-windup_x)*sign,'rows':rows}
            if toward:
                if args.side_throw:
                    launch=next(s for s in rows if s['defender_stun'])
                    assert (launch['defender_vx'],launch['defender_vy'],launch['defender_stun'])==(sign*800,400,13)
                    for old,new in zip(rows,rows[1:]):
                        if old['defender_stun']==0:continue
                        paced=old['phase']!=5 and not old.get('hitstop')
                        vx=old['defender_vx']
                        vy=old['defender_vy']
                        h=old['defender_height']
                        x=old['defender_x']
                        if paced:
                            vx=sign*max(0,sign*vx-(7 if old['defender_air']==2 else 96))
                            x=max(0x1000,min(0xe000,x+vx))
                            if old['defender_air']==2:
                                vy=max(-512,vy-96)
                                h+=vy
                                if h<=0:h=vy=0
                        assert (new['defender_stun'],new['defender_x'],new['defender_height'],new['defender_vx'],new['defender_vy'])==(old['defender_stun']-int(paced),x,h,vx,vy)
                    assert max(s['defender_height'] for s in rows)>0
                    defender_jump,defender_attack=(7,6) if index==0 else (2,3)
                    during=[(8500000,defender_jump,1),(8700000,defender_attack,1),
                            (8900000,defender_jump,0),(9100000,defender_attack,0)]
                    fresh=[(11800000 if args.hitstop else 11000000,defender_jump,1)]
                    observed=capture(name+'-interruption',sorted(events+during+fresh),index,range(64,96))
                    if args.hitstop:
                        assert any(s['hitstop'] and s['defender_buttons']==[1,1] for s in observed)
                        for old,new in zip(observed,observed[1:]):
                            if old['hitstop']:assert new['fighters']==old['fighters'] and new['screen']==old['screen']
                    assert any(s['defender_stun'] and s['defender_air']==0 for s in observed)
                    assert all(s['defender_jump_count']==0 and s['defender_attack']==0 for s in observed if s['frame']<84)
                    assert any(s['defender_jump_count']==1 and s['defender_air']==2 for s in observed)
                    results[name+'-interruption']={'events':sorted(events+during+fresh),'rows':observed}
                    close=5 if index==0 else 0
                    jab=[(3500000,close,1),(4200000,close,0),(4700000,attack,1),(5100000,attack,0)]
                    jab_rows=capture(name+'-jab',jab,index,range(37,69))
                    check_hitstop(jab_rows,False)
                    assert jab_rows[-1]['hits']==1 and jab_rows[-1]['damage']==2
                    assert all(s['defender_stun']==s['defender_height']==0 for s in jab_rows)
                    results[name+'-jab']={'events':jab,'rows':jab_rows}
                if args.stationary_rom:
                    prior=capture(name+'-stationary',events,index,range(45,77),args.stationary_rom)
                    assert {s['speed'] for s in prior if s['side']}=={0}
                    assert prior[-1]['hits']==0 and prior[-1]['damage']==0
                    results[name]['stationary_sha256']=digest(args.stationary_rom.read_bytes())
                jump=2 if index==0 else 7
                jump_events=events+[(11300000 if args.hitstop else 10300000,jump,1)]
                start=75 if args.hitstop else 69
                cancel=capture(name+'-jump',jump_events,index,range(start,start+32))
                entry=next((old,new) for old,new in zip(cancel,cancel[1:]) if old['side']==3 and new['jump']==1)
                assert entry[0]['clock']<14 and entry[1]['side']==0
                assert cancel[-1]['jump_count']==1 and any(s['jump']==2 for s in cancel)
                results[name+'-jump']={'events':jump_events,'rows':cancel}
    if args.ledge_stop:
        # Approach the ledge under normal running and start the move a short
        # distance inside the floor. Leave direction held through the impact.
        for index,key,attack,when,edge,inside in (
                (0,1,3,9700000,16,22), (0,0,3,8400000,224,218),
                (1,5,6,12300000,16,22), (1,4,6,5400000,224,218)):
            events=[(3150000,key,1),(when,attack,1),(when+400000,attack,0)]
            name=f"p{index+1}-ledge-{edge}"
            start=when//130000+3
            rows=capture(name,events,index,range(start,start+32))
            stopped=next(i for i in range(1,len(rows)) if rows[i-1]['speed'] and
                         rows[i]['side'] and (rows[i]['x'],rows[i]['speed'])==(inside*256,0))
            assert abs(rows[stopped-1]['x']-edge*256)<=682
            assert (rows[stopped-1]['speed']<0)==(edge==16)
            held=[s for s in rows[stopped:] if s['side']]
            assert len(held)>=4 and all((s['x'],s['speed'])==(inside*256,0) for s in held)
            results[name]={'events':events,'stop_vbl':rows[stopped]['frame'],'rows':rows}
    if args.side_throw:
        trade=[(3200000,1,1),(3250000,4,1),(6250000,1,0),(6300000,4,0),
               (6430000,0,1),(6440000,5,1),(7050000,3,1),(7051000,6,1)]
        rows=capture('trade',trade,0,range(69,101))
        check_hitstop(rows,True)
        impacts=[s for s in rows if s['own_stun']==s['defender_stun']==13]
        assert impacts and all((s['speed'],s['defender_vx'],s['own_vy'],s['defender_vy'])==
                               (-800,800,400,400) for s in impacts)
        assert all(s['side']==s['defender_side']==s['defender_attack']==0 for s in impacts)
        assert (rows[-1]['damage'],rows[-1]['received_damage'])==(1,1)
        results['simultaneous-throw']={'events':trade,'rows':rows}
    if args.gif:
        from PIL import Image, ImageDraw
        rendered=[]
        for suffix in ('start','end'):
            case='p1_right-'+suffix
            samples=json.loads((out/(case+'.json')).read_text(encoding='utf-8'))['frame_series']['samples']
            blob=(out/(case+'.pbmseq')).read_bytes()
            for sample in samples:
                pic=Image.open(io.BytesIO(blob[sample['offset']:sample['offset']+sample['length']]))
                zoom=pic.crop((128,170,384,274)).resize((768,312),Image.Resampling.NEAREST)
                canvas=Image.new('RGB',(768,342),'white')
                canvas.paste(zoom,(0,0))
                state=results['p1_right']['rows'][sample['frame']-37]
                phase=('Run','Windup','Strike','Recovery')[state['side']]
                ImageDraw.Draw(canvas).text((12,320),f"P1 side tilt | {phase} | speed {state['speed']}/256 px per tick | P2 damage {state['damage']} | VBL {state['frame']}",fill='black')
                rendered.append(canvas)
        rendered[0].save(out/('side-throw.gif' if args.side_throw else 'side-dash.gif'),
                         save_all=True,append_images=rendered[1:],duration=70,loop=0,disposal=2)
    report=dict(status='pass',**identities,cases=results)
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({**identities,'cases':len(results),'status':'pass'}))


if __name__=='__main__':
    main()
