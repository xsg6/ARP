class GuardAudit {
static boolean expected(char c) { return c > 0x1f && c < 0x7f; }
static boolean check0(char c) { return c >= 0x20 && c <= 0x7e; }
static boolean check1(char c) { return c >= 0x1f && c <= 0x7e; }
static boolean check2(char c) { return c >= 0x20 && c <= 0x7e; }
static boolean check3(char c) { return c >= 0x20 && c < 0x7f; }
static boolean check4(char c) { return c > 0x1f && c <= 0x7e; }
public static void main(String[] args) {
int count0=0; int first0=-1; for(int c=0;c<=65535;c++) if(check0((char)c)!=expected((char)c)){count0++; if(first0<0)first0=c;}
System.out.println("0,"+count0+","+first0);
int count1=0; int first1=-1; for(int c=0;c<=65535;c++) if(check1((char)c)!=expected((char)c)){count1++; if(first1<0)first1=c;}
System.out.println("1,"+count1+","+first1);
int count2=0; int first2=-1; for(int c=0;c<=65535;c++) if(check2((char)c)!=expected((char)c)){count2++; if(first2<0)first2=c;}
System.out.println("2,"+count2+","+first2);
int count3=0; int first3=-1; for(int c=0;c<=65535;c++) if(check3((char)c)!=expected((char)c)){count3++; if(first3<0)first3=c;}
System.out.println("3,"+count3+","+first3);
int count4=0; int first4=-1; for(int c=0;c<=65535;c++) if(check4((char)c)!=expected((char)c)){count4++; if(first4<0)first4=c;}
System.out.println("4,"+count4+","+first4);
}
}
