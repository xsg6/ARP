"""Two targeted, finite public-interface contrasts. No browser or script execution."""
from cases import put,P
import json
JS='Jsoup-24'
JD='JacksonDatabind-83'
order=[JD,JS]
probes={}
values={}
expected={}
def add(b,pkg,x,body,e):
 assert len(x)==len(e)==len(set(x))==16
 put(b,pkg,x,body)
 probes[b]=P[b]
 values[b]=x
 expected[b]=e
# Literal text in a script data node. No active evaluation.
endings=["</s'",'</sc"','</scr!',"</scri?",'</scrip;',"</ScR'",'</x>', '</code ',
         '</q/', '</x9', '</x-y', '</scriptX!', 'plain"', "solo'", '</7.', 'safe']
contents=['<!--p '+v+' q-->' for v in endings[:14]]+['<!--p '+endings[14]+' q-->',endings[15]]
add(JS,'org.jsoup',['<script>'+v+'</script><span>trail</span>' for v in contents],'''
 org.jsoup.nodes.Document doc=Jsoup.parseBodyFragment(s);
 org.jsoup.select.Elements scripts=doc.getElementsByTag("script");
 v=scripts.size()+"/"+scripts.get(0).data()+"/"+doc.getElementsByTag("span").text();
''',['V:1/'+v+'/trail' for v in contents])
# Each case creates a fresh mapper. Prefix specifies the handler response policy.
fallback='21436587-1234-4321-9999-0123456789ab'
legal=['11223344-5566-7788-99aa-bbccddeeff00','BBAA9988-7766-5544-3322-1100FFEEDDCC']
invalid=['short7','01234567-89ab-cdef','no_uuid_900','A0','wrong uuid v2','0102030405060708090a0b0c0d0e0f10',
 'abcdef00-0123-4567-89ab-0123456789a','abcdef00-0123-4567-89ab-0123456789abc','recover-null-A','recover-null-B',
 'fall-through-A','fall-through-B']
requests=[mode+':'+json.dumps(s) for mode,s in zip('R'*8+'N'*2+'D'*2+'RRRN',invalid+legal+[None,legal[0]])]
add(JD,'com.fasterxml.jackson.databind',requests,'''
 final char policy=s.charAt(0);
 final String json=s.substring(2);
 final int[] seen={0};
 final boolean[] correctTarget={true};
 ObjectMapper m=new ObjectMapper();
 m.addHandler(new com.fasterxml.jackson.databind.deser.DeserializationProblemHandler(){
  @Override public Object handleWeirdStringValue(DeserializationContext c,Class<?> type,String text,String message) throws IOException {
   seen[0]++;
   correctTarget[0]&=type==UUID.class && json.equals("\\""+text+"\\"");
   if(policy=='D')return NOT_HANDLED;
   if(policy=='N')return null;
   return UUID.fromString("'''+fallback+'''");
  }
 });
 UUID parsed=m.readValue(json,UUID.class);
 v=String.valueOf(parsed)+"/"+seen[0]+"/"+correctTarget[0];
''',['V:'+fallback+'/1/true']*8+['V:null/1/true']*2+[None,None]+
    ['V:'+z.lower()+'/0/true' for z in legal+['null',legal[0]]])
assert set(probes)==set(order)
