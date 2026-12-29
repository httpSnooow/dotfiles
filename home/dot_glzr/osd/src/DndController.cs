using System;
using System.Runtime.InteropServices;

namespace GlazeOsd
{
    internal static class DndController
    {
        public const string ProfileUnrestricted = "Microsoft.QuietHoursProfile.Unrestricted";
        public const string ProfilePriorityOnly = "Microsoft.QuietHoursProfile.PriorityOnly";
        public const string ProfileAlarmsOnly = "Microsoft.QuietHoursProfile.AlarmsOnly";

        private static readonly Guid ClsidQuietHoursSettings = new Guid("F53321FA-34F8-4B7F-B9A3-361877CB94CF");

        [ComImport]
        [Guid("6BFF4732-81EC-4FFB-AE67-B6C1BC29631F")]
        [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IQuietHoursSettings
        {
            [PreserveSig]
            int get_UserSelectedProfile([MarshalAs(UnmanagedType.LPWStr)] out string profileId);

            [PreserveSig]
            int put_UserSelectedProfile([MarshalAs(UnmanagedType.LPWStr)] string profileId);
        }

        public static bool IsDndProfile(string profileId)
        {
            if (string.IsNullOrWhiteSpace(profileId))
                return false;
            return !string.Equals(profileId.Trim(), ProfileUnrestricted, StringComparison.OrdinalIgnoreCase);
        }

        public static string ComputeNextToggleProfile(string currentProfileId)
        {
            return IsDndProfile(currentProfileId) ? ProfileUnrestricted : ProfilePriorityOnly;
        }

        public static bool ToggleDnd(out bool dndEnabled)
        {
            dndEnabled = false;
            object comObj = null;
            try
            {
                Type comType = Type.GetTypeFromCLSID(ClsidQuietHoursSettings);
                if (comType == null)
                    return false;

                comObj = Activator.CreateInstance(comType);
                IQuietHoursSettings settings = comObj as IQuietHoursSettings;
                if (settings == null)
                    return false;

                string current;
                int hrGet = settings.get_UserSelectedProfile(out current);
                if (hrGet != 0)
                    return false;

                string target = ComputeNextToggleProfile(current);
                int hrPut = settings.put_UserSelectedProfile(target);
                if (hrPut != 0)
                    return false;

                dndEnabled = IsDndProfile(target);
                return true;
            }
            catch
            {
                return false;
            }
            finally
            {
                if (comObj != null)
                {
                    try { Marshal.FinalReleaseComObject(comObj); } catch { }
                }
            }
        }
    }
}
