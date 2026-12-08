import random
from random import Random


def dragonfly_port(rID, source, dest, gA = 8, gP = 4):
    _grp_num_routers = gA
    _grp_num_nodes = _grp_num_routers * gP
    out_port = -1
    grp_ID = int(rID / _grp_num_routers)
    dest_grp_ID = int(dest / _grp_num_nodes)
    grp_output = -1
    grp_RID = -1

    if dest_grp_ID == grp_ID:
        grp_RID = int(dest / gP)
    else:
        if grp_ID > dest_grp_ID:
            grp_output = dest_grp_ID
        else:
            grp_output = dest_grp_ID - 1
        grp_RID = int(grp_output / gP) + grp_ID * _grp_num_routers

    if dest >= rID*gP and dest < (rID+1)*gP:
        out_port = dest % gP
    elif grp_RID == rID:
        out_port = gP + (gA - 1) + grp_output % (gP)
    else:
        assert (grp_RID!=-1)
        if rID < grp_RID:
            out_port = (grp_RID %_grp_num_routers) - 1 + gP
        else:
            out_port = (grp_RID %_grp_num_routers) + gP

    assert (out_port != -1)
    return out_port

def getPortToRouter(gP):
    _a = gP * 2
    _p = gP
    totalRouters = (gP * 2 * gP + 1) * gP * 2
    totalPorts = gP * 4 - 1
    allPortToRouter = [[0 for i in range(totalPorts)] for j in range(totalRouters)]

    for node in range(totalRouters):
        grp_ID = int(node / _a)
        pos = node % _a
        grpRouterBegin = grp_ID * _a
        for i in range(_a-1):
            portRouter = -1
            if i < pos:
                portRouter = grpRouterBegin + i
            else:
                portRouter = grpRouterBegin + i + 1
            allPortToRouter[node][gP + i] = portRouter

        for i in range(gP):
            portRouter = -1
            destGroup = pos * _p + i
            if destGroup >= grp_ID:
                destGroup += 1
            if grp_ID < destGroup:
                portRouter = destGroup * _a + (grp_ID / _p)
            else:
                portRouter = destGroup * _a + int((grp_ID - 1) / _p)
            allPortToRouter[node][3*gP-1+i] = int(portRouter)
    return allPortToRouter

def allPaths(gP, allPortToRouter, seed = 10):
    totalRouters = (gP * 2 * gP + 1) * gP * 2
    _nodes = totalRouters * gP
    _dest = [-1 for i in range(_nodes)]
    random.seed(seed)
    for i in range(_nodes):
        ind = random.randint(0,_nodes-1-i)
        j = 0
        cnt = 0
        while cnt < ind or _dest[j] != -1:
            if _dest[j] == -1:
                cnt += 1
            j += 1
            assert (j < _nodes)
        _dest[j] = i
    # return _dest

    gA = 2 * gP
    nodesAllPaths = [[] for i in range(_nodes)]
    nodesAllChannles = [[] for i in range(_nodes)]
    portPerRouter = 4 * gP - 1
    allChannelsCnt = [0 for i in range(totalRouters * portPerRouter)]
    allCongestType = [0 for i in range(_nodes)]

    for i in range(_nodes):
        srcRouter = int(i/gP)
        dest = _dest[i]
        destRouter = int(dest/gP)
        curRouter = srcRouter
        cnt = 0
        while curRouter != destRouter:
            nextPort = dragonfly_port(curRouter, i, dest, gA, gP)
            nextRouter = allPortToRouter[curRouter][nextPort]
            assert (nextRouter < totalRouters)
            nodesAllPaths[i].append(nextPort)
            curChannle = curRouter * portPerRouter + nextPort
            nodesAllChannles[i].append(curChannle)
            allChannelsCnt[curChannle] += 1
            curRouter = nextRouter
            cnt += 1
            assert (cnt<=3)

    globalPortBegin = 3 * gP - 1

    for i in range(_nodes):
        congestType = 0
        curPath = nodesAllPaths[i]
        curChannles = nodesAllChannles[i]
        for j in range(len(curPath)):
            thisPort = curPath[j]
            thisChannle = curChannles[j]
            if allChannelsCnt[thisChannle] > 1:
                if thisPort < globalPortBegin:
                    if j == 0:
                        congestType += 4
                    else:
                        congestType += 1
                else:
                    congestType += 2
        allCongestType[i] = congestType

    typeClassCnt = [0 for i in range(8)]
    for i in range(_nodes):
        typeClassCnt[allCongestType[i]] += 1
    # return nodesAllPaths, nodesAllChannles, _dest, allCongestType, allChannelsCnt, typeClassCnt
    return typeClassCnt

def myTest(gP = 4, epoch = 20, seed = 0):
    allPortToRouter = getPortToRouter(gP)
    typeClassCnt = [0 for i in range(8)]
    for i in range(epoch):
        temp = allPaths(gP, allPortToRouter, seed)
        seed += 100000
        for j in range(8):
            typeClassCnt[j] += temp[j]
    total_nodes = (gP * gP * 2) * (gP * gP * 2 + 1)

    for j in range(8):
        typeClassCnt[j] /= epoch
        typeClassCnt[j] /= total_nodes
        typeClassCnt[j] *= 100
    print(f"gP = {gP}, typeClassCnt = {typeClassCnt}")
    return typeClassCnt
