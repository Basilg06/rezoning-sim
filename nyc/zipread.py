import urllib.request, io, zipfile, sys
class R(io.RawIOBase):
    def __init__(s,u):
        s.u=u; s.p=0; s.n=int(urllib.request.urlopen(urllib.request.Request(u,method='HEAD',headers={'User-Agent':'Mozilla/5.0'}),timeout=30).headers['Content-Length'])
    def seekable(s): return True
    def readable(s): return True
    def tell(s): return s.p
    def seek(s,o,w=0): s.p=o if w==0 else s.p+o if w==1 else s.n+o; return s.p
    def readinto(s,b):
        if s.p>=s.n: return 0
        e=min(s.n,s.p+len(b))-1
        d=urllib.request.urlopen(urllib.request.Request(s.u,headers={'Range':f'bytes={s.p}-{e}','User-Agent':'Mozilla/5.0'}),timeout=120).read()
        b[:len(d)]=d; s.p+=len(d); return len(d)
def opn(u): return zipfile.ZipFile(io.BufferedReader(R(u),1<<22))
if __name__=='__main__':
    for u in sys.argv[1:]:
        z=opn(u); L=z.infolist(); print(u,len(L))
        for i in L[:60]: print('  ',i.filename,i.file_size,i.compress_size)
