"""Actual Transmission + LibSerialize/LibDeflate, Python RFC1951 crosswire.

Python zlib is a native-service MODEL, not evidence about the running client.
Only the opt-in encoder is adapted; the legacy decoder remains authoritative.
"""
import importlib
import os
from pathlib import Path
import unittest
import zlib

ROOT = Path(os.environ.get("WA_TEST_ROOT", Path(__file__).resolve().parents[1]))


def machine(engine):
    vm = importlib.import_module("lupa." + engine).LuaRuntime(encoding=None, unpack_returned_tuples=True)
    vm.execute(b'''strmatch=string.match;strfind=string.find;strsub=string.sub;format=string.format
      Private={};WeakAuras={};function time()return 100 end
    ''')
    for path in ["WeakAuras/Libs/LibStub/LibStub.lua", "WeakAuras/Libs/LibSerialize/LibSerialize.lua", "WeakAuras/Libs/LibDeflate/LibDeflate.lua"]:
        vm.execute((ROOT / path).read_bytes())
    vm.eval(b"function(s)assert(loadstring(s))('WeakAuras',Private)end")((ROOT / "WeakAuras/WrathCompat.lua").read_bytes())
    text = (ROOT / 'WeakAuras/Transmission.lua').read_text('utf-8-sig')
    text = text[text.index('local compressedTablesCache = {}'):text.index('function Private.DisplayToString(')]
    vm.execute(b'''local LibSerialize=LibStub('LibSerialize');local LibDeflate=LibStub('LibDeflate')
      local configForLS={errorOnUnserializableType=false};local configForDeflate={level=9}
      local L=setmetatable({},{__index=function(_,k)return k end})
    ''' + text.encode('utf-8') + b'''TestEncode=TableToString;TestDecode=StringToTable
      Enum={CompressionMethod={Deflate=0},CompressionLevel={OptimizeForSize=2}}
      payload={id='Synthetic',uid='UID',text=string.char(0,1,128,255),array={1,2,3},enabled=false}
    ''')
    calls = []

    def compress(raw, method, level):
        calls.append((len(raw), method, level))
        assert method == 0 and level == 2
        obj = zlib.compressobj(9, zlib.DEFLATED, -15)
        return obj.compress(raw) + obj.flush()

    vm.globals()[b'NativeCompress'] = compress
    vm.execute(b'C_EncodingUtil={CompressString=function(...)return NativeCompress(...)end}')
    return vm, calls


class Cases:
    engine = None

    def setUp(self):
        self.vm, self.calls = machine(self.engine)

    def check(self, code):
        self.vm.execute(code.encode('utf-8'))

    def test_default_legacy_and_cache_do_not_call_native(self):
        self.check("local a=TestEncode(payload,true);assert(a==TestEncode(payload,true));assert(TestDecode(a,true).text==payload.text)")
        self.assertEqual(self.calls, [])

    def test_actual_print_and_addon_channel_binary_roundtrip_and_peer_decode(self):
        self.check("""
        Private.SetWrathNativeCompressionPilot(true)
        local print=TestEncode(payload,true);local addon=TestEncode(payload,false)
        assert(print:sub(1,6)=='!WA:2!'and addon:sub(1,6)=='!WA:2!')
        local a,b=TestDecode(print,true),TestDecode(addon,false)
        assert(a.uid=='UID'and a.text==payload.text and a.enabled==false and b.text==payload.text)
        local lib=LibStub('LibDeflate');raw=lib:DecodeForPrint(print:sub(7));decoded=lib:DecompressDeflate(raw)
        """)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(zlib.decompress(self.vm.globals()[b'raw'], -15), self.vm.globals()[b'decoded'])

    def test_native_reads_real_LibDeflate_raw_stream_model(self):
        self.check("raw=LibStub('LibDeflate'):CompressDeflate(string.rep('binary'..string.char(0,255),128),{level=9})")
        self.assertEqual(zlib.decompress(self.vm.globals()[b'raw'], -15), (b'binary\0\xff') * 128)

    def test_raw_binary_empty_all_byte_and_long_corpus_crosswire(self):
        self.check('Private.SetWrathNativeCompressionPilot(true)')
        encode = self.vm.eval(b"function(raw)return Private.CompressWrathDeflate(LibStub('LibDeflate'),raw,{level=9})end")
        for raw in (b'', b'\0', bytes(range(256)), b'\xff\0Wrath' * 1024):
            compressed = encode(raw)
            self.assertEqual(zlib.decompress(compressed, -15), raw)

    def test_nil_false_error_and_malformed_native_output_fall_back_exact_wire(self):
        for result in ["return nil", "return false", "error('native fault')", "return 'not deflate'", "return ''",
                       "return LibStub('LibDeflate'):CompressDeflate('wrong payload')",
                       "return NativeCompress(...)..'TRAILING'"]:
            self.setUp()
            self.check("""
            local expected=LibStub('LibDeflate'):CompressDeflate('binary'..string.char(0,255),{level=9})
            Private.SetWrathNativeCompressionPilot(true);C_EncodingUtil.CompressString=function(...)""" + result + """ end
            local output=Private.CompressWrathDeflate(LibStub('LibDeflate'),'binary'..string.char(0,255),{level=9})
            assert(output==expected)
            """)

    def test_missing_partial_or_wrong_enum_does_not_call_native(self):
        for setup in ['C_EncodingUtil=nil', 'C_EncodingUtil={}', 'Enum=nil', 'Enum.CompressionMethod.Deflate=1', 'Enum.CompressionLevel.OptimizeForSize=9']:
            self.setUp()
            self.check('Private.SetWrathNativeCompressionPilot(true);' + setup + ";local a=TestEncode(payload,true);assert(TestDecode(a,true).uid=='UID')")
            self.assertEqual(self.calls, [])

    def test_late_install_remove_recovery_and_non_level9_configuration(self):
        self.check("""
        Private.SetWrathNativeCompressionPilot(true);local api=C_EncodingUtil;C_EncodingUtil=nil
        local lib=LibStub('LibDeflate');Private.CompressWrathDeflate(lib,'first',{level=9})
        C_EncodingUtil=api;Private.CompressWrathDeflate(lib,'second',{level=9})
        Private.CompressWrathDeflate(lib,'third',{level=1});Private.SetWrathNativeCompressionPilot(false)
        Private.CompressWrathDeflate(lib,'fourth',{level=9})
        """)
        self.assertEqual(len(self.calls), 1)

    def test_legacy_decoder_retains_malformed_and_trailing_policy(self):
        self.check("""
        local lib=LibStub('LibDeflate');local wire=TestEncode(payload,true)
        local binary=lib:DecodeForPrint(wire:sub(7));local withTail='!WA:2!'..lib:EncodeForPrint(binary..'tail')
        assert(TestDecode(withTail,true).uid=='UID')
        assert(type(TestDecode('!WA:2!'..lib:EncodeForPrint('invalid'),true))=='string')
        Private.SetWrathNativeCompressionPilot(true);assert(TestDecode(withTail,true).uid=='UID')
        """)

    def test_crosswire_validation_mutant_cannot_emit_wrong_payload(self):
        text = (ROOT / 'WeakAuras/WrathCompat.lua').read_text('utf-8-sig')
        text = text.replace('decoded == source and remaining == 0', 'true', 1)
        self.vm.eval(b"function(s)assert(loadstring(s))('WeakAuras',Private)end")(text.encode('utf-8'))
        with self.assertRaises(Exception):
            self.check("""
            Private.SetWrathNativeCompressionPilot(true)
            C_EncodingUtil.CompressString=function()return LibStub('LibDeflate'):CompressDeflate('WRONG')end
            local lib=LibStub('LibDeflate');local result=Private.CompressWrathDeflate(lib,'RIGHT',{level=9})
            assert(lib:DecompressDeflate(result)=='RIGHT','crosswire mutant')
            """)


for _engine in ('lua51', 'luajit21'):
    globals()['Test_' + _engine] = type('Test_' + _engine, (Cases, unittest.TestCase), {'engine': _engine})

if __name__ == '__main__':
    unittest.main()
