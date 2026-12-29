import { useCallback, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View, useColorScheme } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Constants from 'expo-constants';
import { router, useFocusEffect } from 'expo-router';
import { BottomTabInset, Brand, Colors, Fonts, MaxContentWidth, Radius, Spacing, ThemeColors } from '@/constants/theme';
import { getGlobalMarketSelection, type GlobalMarketSelection } from '@/lib/global-market-selection';
import { getSelectedGlobalCompany } from '@/lib/global-company-selection';
import type { GlobalInstrument } from '@/lib/global-api';
import { checkForUpdateInteractive } from '@/lib/app-update';
import { agentFlags } from '@/lib/agent-format';
import { sessionGlobalStatus } from '@/lib/global-api';
import { useAgentLang } from '@/lib/agent-lang';
import { AI_ANALYSIS_SERVER_ROUTE_AVAILABLE } from '@/lib/help-guides';
import { tr } from '@/lib/agent-i18n';
import { smbAvailable } from '@/lib/smb-api';
import { smbText } from '@/lib/smb-i18n';
import { SMB_TEST_BUILD } from '@/lib/smb-test-server';
import { WORKSPACE_TEXT, useWorkspace } from '@/lib/workspace';

type Item = { icon:string; title:string; sub:string; onPress:()=>void; accent?:string };

function Row({item,colors}:{item:Item;colors:ThemeColors}){
  return <Pressable onPress={item.onPress} style={({pressed})=>[styles.row,{backgroundColor:colors.backgroundElement,opacity:pressed ? .75 : 1}]}>
    <View style={[styles.icon,{backgroundColor:`${item.accent||Brand.primary}22`}]}><Text style={styles.emoji}>{item.icon}</Text></View>
    <View style={{flex:1}}><Text style={[styles.rowTitle,{color:colors.text}]}>{item.title}</Text><Text style={[styles.rowSub,{color:colors.textSecondary}]}>{item.sub}</Text></View><Text style={[styles.chevron,{color:colors.textSecondary}]}>›</Text>
  </Pressable>;
}

export default function MoreScreen(){
  const colors=useColorScheme()==='dark'?Colors.dark:Colors.light;
  const[market,setMarket]=useState<GlobalMarketSelection|null>(null);
  const[company,setCompany]=useState<GlobalInstrument|null>(null);
  useFocusEffect(useCallback(()=>{Promise.all([getGlobalMarketSelection(),getSelectedGlobalCompany()]).then(([m,c])=>{setMarket(m);setCompany(c)});},[]));
  const[accuracyOn,setAccuracyOn]=useState(false);
  const[lang]=useAgentLang();
  const[smbOn,setSmbOn]=useState(false);
  useFocusEffect(useCallback(()=>{smbAvailable().then(setSmbOn);},[]));   // rows appear only when the server has the small-business flag on
  useFocusEffect(useCallback(()=>{sessionGlobalStatus().then(st=>setAccuracyOn(agentFlags(st).accuracy));},[]));
  const{workspace}=useWorkspace();
  const version=Constants.expoConfig?.version||'0.1.0';
  const items:Item[]=[
    {icon:'📖',title:'How to use BIAP Global',sub:'Step-by-step research workflow, data evidence, agent interpretation and paper portfolios.',onPress:()=>router.push('/how-to' as never),accent:Brand.primary},
    {icon:'🧩',title:'BIAP Modules',sub:'Data, KPI, business development and financial modeling on the same Global issuer schema.',onPress:()=>router.push('/modules'),accent:Brand.primary},
    {icon:'🌍',title:'Country & Exchange',sub:market?`${market.countryName} • ${market.exchangeLabel}`:'Choose the market context used across BIAP.',onPress:()=>router.push('/global'),accent:'#0ea5e9'},
    {icon:'📈',title:'Selected Company',sub:company?`${company.ticker} • ${company.name}`:'Open Market and select a listed company for cross-module analysis.',onPress:()=>router.push('/market'),accent:Brand.positive},
    {icon:'🔌',title:'Private Data Connections',sub:'CSV/Excel and company data for CRM, pricing, journey, unit economics and internal KPIs.',onPress:()=>router.push('/data-connect' as never),accent:Brand.dataViolet},
    {icon:'💼',title:'Portfolio Agent',sub:'Capital, FX, cash reserve, risk tolerance and concentration-aware allocation.',onPress:()=>router.push('/portfolio'),accent:Brand.secondary},
    {icon:'🧠',title:'Kiasha',sub:'Evidence-gated market scan and ranked stock ideas for the selected market.',onPress:()=>router.push('/kiasha'),accent:'#7c3aed'},
    ...(AI_ANALYSIS_SERVER_ROUTE_AVAILABLE?[{icon:'✨',title:'AI Company Analysis',sub:'Strengths, weaknesses, risks and missing data written from stored BIAP results. AI-generated, not investment advice.',onPress:()=>router.push('/ai-analysis' as never),accent:'#7c3aed'} as Item]:[]),
    {icon:'🔎',title:'Audit Analysis',sub:'Accruals, cash-flow divergence, Beneish, Altman and Zmijewski checks on stored data, with inputs and sources.',onPress:()=>router.push('/audit' as never),accent:Brand.warning},
    {icon:'📒',title:'Accounting & ERP Agent',sub:'Scan or upload invoices, check them, and prepare journal entries for your approval. Drafts only; nothing is posted or paid.',onPress:()=>router.push('/accounting' as never),accent:Brand.dataViolet},
    ...(SMB_TEST_BUILD?[{icon:'🧪',title:'My Company: test server',sub:'Test build only. Address and test token of the test backend.',onPress:()=>router.push('/smb-test-server' as never),accent:Brand.warning} as Item]:[]),
    ...(smbOn?[
      {icon:'🏠',title:'My Company dashboard',sub:'Management dashboard with all analysis modules, including Cash Flow.',onPress:()=>router.push('/smb-home' as never),accent:Brand.primary} as Item,
      {icon:'📥',title:'My Company: Import Data',sub:'Excel workbook with all modules, CSV, PDF statement or accounting. Preview before saving.',onPress:()=>router.push('/smb-import' as never),accent:Brand.positive} as Item,
      {icon:'🧩',title:'My Company: Modules',sub:'The analysis modules (KPI to Cash Flow) and their status.',onPress:()=>router.push('/smb-modules' as never),accent:Brand.primary} as Item,
      {icon:'🏢',title:'My Company: Companies',sub:'Create, select and manage company profiles and the demo company.',onPress:()=>router.push('/smb-companies' as never),accent:Brand.dataViolet} as Item,
      {icon:'🏛️',title:'My Company: Listed company data',sub:'Official statements, market data and history for a Publicly Listed Company profile.',onPress:()=>router.push('/smb-listed' as never),accent:Brand.dataViolet} as Item,
      {icon:'🏪',title:smbText('en','moreDataTitle'),sub:smbText('en','moreDataSub'),onPress:()=>router.push('/smb-data' as never),accent:Brand.positive} as Item,
      {icon:'📊',title:smbText('en','moreResultsTitle'),sub:smbText('en','moreResultsSub'),onPress:()=>router.push('/smb-results' as never),accent:Brand.primary} as Item,
      {icon:'🧭',title:smbText('en','moreAdvisorTitle'),sub:smbText('en','moreAdvisorSub'),onPress:()=>router.push('/smb-advisor' as never),accent:Brand.warning} as Item,
      {icon:'🔗',title:smbText('en','moreAccountingTitle'),sub:smbText('en','moreAccountingSub'),onPress:()=>router.push('/smb-accounting' as never),accent:Brand.dataViolet} as Item,
    ]:[]),
    {icon:'🏦',title:'Trade at a Broker',sub:'Open a licensed broker’s official platform. BIAP never receives orders, passwords or funds.',onPress:()=>router.push('/broker' as never),accent:Brand.positive},
    ...(accuracyOn?[{icon:'🎯',title:tr(lang,'trackCardTitle'),sub:tr(lang,'trackCardSub'),onPress:()=>router.push('/track-record' as never),accent:Brand.positive} as Item]:[]),
    {icon:'🧾',title:'Orders / Execution',sub:'Paper-first execution area. Global live brokerage remains disabled until a broker adapter is approved.',onPress:()=>router.push('/orders'),accent:Brand.warning},
    {icon:WORKSPACE_TEXT[workspace].icon,title:'Workspace',sub:`${WORKSPACE_TEXT[workspace].title}. Tap to switch.`,onPress:()=>router.push('/workspace' as never),accent:Brand.primary},
    {icon:'👤',title:'Profile & Settings',sub:'Account and app settings.',onPress:()=>router.push('/profile'),accent:'#64748b'},
    {icon:'🔄',title:'Check for updates',sub:`Installed version ${version}. Download the newest BIAP Global APK.`,onPress:()=>{void checkForUpdateInteractive();},accent:Brand.primary},
  ];
  return <SafeAreaView style={[styles.safe,{backgroundColor:colors.background}]}><ScrollView contentContainerStyle={styles.content}><View style={styles.max}>
    <View style={styles.header}><Text style={[styles.title,{color:colors.text}]}>More</Text><Text style={[styles.sub,{color:colors.textSecondary}]}>BIAP Global tools, modules and configuration</Text></View>
    <View style={[styles.hero,{backgroundColor:colors.backgroundElement}]}><Text style={styles.eyebrow}>BIAP GLOBAL • v{version}</Text><Text style={[styles.heroTitle,{color:colors.text}]}>About BIAP Global</Text><Text style={[styles.heroText,{color:colors.textSecondary}]}>BIAP Global is an evidence-gated multi-agent research platform for financial analysis, financial distress assessment and business intelligence. Its purpose is to make complex financial evidence transparent, comparable within the appropriate market, and reproducible for researchers and analysts.</Text><Text style={[styles.heroText,{color:colors.textSecondary}]}>It normalizes exchange prices and company filings, combines six scoring agents with evidence checks, provides risk, performance, credit and audit views, and supports paper portfolio research. Business modules offer public issuer baselines and private dataset exploration.</Text><Text style={[styles.heroText,{color:colors.textSecondary}]}>Missing inputs remain unavailable. Official and fallback sources, dates, confidence and model limitations matter. A score is not a proven forecast, a credit decision or investment advice. Private data is kept separate and live trading is disabled.</Text></View>
    {items.map(item=><Row key={item.title} item={item} colors={colors}/>)}
    <View style={[styles.status,{backgroundColor:colors.backgroundElement}]}><Text style={[styles.statusTitle,{color:colors.text}]}>Execution status</Text><Text style={[styles.statusText,{color:colors.textSecondary}]}>Research, market scanning and Portfolio Agent are enabled. Live brokerage is OFF in this build. A future broker adapter must pass market permissions, contract mapping, costs, risk gates and compliance review before orders can be sent.</Text></View>
  </View></ScrollView></SafeAreaView>;
}

const styles=StyleSheet.create({safe:{flex:1},content:{paddingHorizontal:Spacing.three,paddingBottom:BottomTabInset+Spacing.four},max:{maxWidth:MaxContentWidth,width:'100%',alignSelf:'center'},header:{paddingTop:Spacing.four,paddingBottom:Spacing.three},title:{fontFamily:Fonts.sans,fontSize:25,fontWeight:'900'},sub:{fontFamily:Fonts.sans,fontSize:11,marginTop:3},hero:{borderRadius:Radius.lg,padding:Spacing.four,marginBottom:Spacing.three},eyebrow:{color:Brand.primary,fontFamily:Fonts.mono,fontSize:9,fontWeight:'900'},heroTitle:{fontFamily:Fonts.sans,fontSize:18,fontWeight:'900',marginTop:7},heroText:{fontFamily:Fonts.sans,fontSize:10.5,lineHeight:17,marginTop:5},row:{borderRadius:Radius.md,padding:Spacing.three,marginBottom:8,flexDirection:'row',alignItems:'center',gap:12},icon:{width:42,height:42,borderRadius:Radius.sm,alignItems:'center',justifyContent:'center'},emoji:{fontSize:20},rowTitle:{fontFamily:Fonts.sans,fontSize:13,fontWeight:'900'},rowSub:{fontFamily:Fonts.sans,fontSize:9.5,lineHeight:15,marginTop:3},chevron:{fontSize:24},status:{borderRadius:Radius.lg,padding:Spacing.four,marginTop:Spacing.three},statusTitle:{fontFamily:Fonts.sans,fontSize:13,fontWeight:'900'},statusText:{fontFamily:Fonts.sans,fontSize:9.5,lineHeight:15,marginTop:5}});