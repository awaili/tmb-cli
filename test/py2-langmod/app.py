def counts(d):
    return d.iteritems()
def range10():
    return [x for x in xrange(10)]
def log(msg):
    print "msg:", msg
def safe(d):
    try:
        return d["k"]
    except KeyError, e:
        print "missing:", e
        return None
